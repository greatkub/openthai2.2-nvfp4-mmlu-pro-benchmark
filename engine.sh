#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
PROJECT_DIR="$PWD"
IMAGE='vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67'
MODEL_REVISION='bdd53243ed1491a4d93299df7e3c4d43bac3b0dc'
CONTAINER='openthai-mmlu-inference'
LABEL='org.openthai-mmlu.project'
PORT=18083
mkdir -p logs checkpoints runtime/cache runtime/home

owned_container() {
  [[ "$(docker inspect "$CONTAINER" --format "{{index .Config.Labels \"$LABEL\"}}" 2>/dev/null || true)" == "$PROJECT_DIR" ]]
}

case "${1:-status}" in
  start)
    if docker inspect "$CONTAINER" >/dev/null 2>&1; then
      owned_container || { echo "Refusing to alter unrelated container: $CONTAINER" >&2; exit 1; }
      if [[ "$(docker inspect "$CONTAINER" --format '{{.State.Running}}')" == true ]]; then
        echo "Benchmark inference container is already running."
        exit 0
      fi
      docker rm "$CONTAINER" >/dev/null
    fi
    [[ -s runtime/model/WEIGHTS_VERIFIED.json ]] || { echo 'Run ./setup.sh before starting inference.' >&2; exit 1; }
    python3 - "$MODEL_REVISION" <<'PY'
import json,sys
x=json.load(open('runtime/model/WEIGHTS_VERIFIED.json'))
assert x['revision']==sys.argv[1] and x['verified'] and x['weight_files']==12, 'Unverified checkpoint'
from pathlib import Path
for entry in x['files']:
    stat=(Path('runtime/model')/entry['path']).stat()
    assert (stat.st_size,stat.st_mtime_ns)==(entry['bytes'],entry['mtime_ns']), 'Checkpoint changed; rerun setup verification'
PY
    # Keep the original ModelOpt mixed-precision checkpoint and BF16 KV cache.
    # No online/requantization flags, speculative model, or external tools.
    docker run -d --name "$CONTAINER" --label "$LABEL=$PROJECT_DIR" \
      --gpus device=0 --shm-size 4g --cpus 12 --memory 96g --memory-swap 96g \
      --user "$(id -u):$(id -g)" --workdir /runtime \
      -p "127.0.0.1:$PORT:8000" \
      -v "$PROJECT_DIR/runtime/model:/model:ro" \
      -v "$PROJECT_DIR/runtime/cache:/runtime/cache" \
      -v "$PROJECT_DIR/runtime/home:/runtime/home" \
      -e HOME=/runtime/home -e HF_HOME=/runtime/cache/huggingface \
      -e XDG_CACHE_HOME=/runtime/cache -e VLLM_CACHE_ROOT=/runtime/cache/vllm \
      -e TRITON_CACHE_DIR=/runtime/cache/triton -e HF_HUB_OFFLINE=1 \
      -e TRANSFORMERS_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 \
      -e VLLM_DO_NOT_TRACK=1 -e DO_NOT_TRACK=1 \
      "$IMAGE" /model \
      --served-model-name OpenThai2.2-Qwen4-35b-a3b-NVFP4 \
      --trust-remote-code --language-model-only \
      --host 0.0.0.0 --port 8000 --seed 12345 \
      --generation-config vllm --dtype auto --kv-cache-dtype auto \
      --max-model-len 16384 --gpu-memory-utilization 0.60 \
      --max-num-seqs 32 --max-num-batched-tokens 4096 \
      --enable-prefix-caching --disable-flashinfer-autotune \
      --reasoning-parser qwen4 > checkpoints/engine_container_id
    docker inspect "$CONTAINER" > logs/engine_container.json
    nohup docker logs -f "$CONTAINER" > logs/engine.log 2>&1 < /dev/null &
    echo "$!" > checkpoints/engine_log.pid
    echo "Engine starting: http://127.0.0.1:$PORT (only loopback published)"
    echo 'Inspect startup with ./engine.sh logs'
    ;;
  wait)
    deadline=$((SECONDS + ${ENGINE_WAIT_SECONDS:-3600}))
    while (( SECONDS < deadline )); do
      if curl --noproxy '*' --fail --silent "http://127.0.0.1:$PORT/health" >/dev/null; then
        python3 - <<'PY'
import json,pathlib,re
p=pathlib.Path('provenance/engine_metadata.json');x=json.loads(p.read_text());x['engine_model_load_verified']=True
log=pathlib.Path('logs/engine.log').read_text(errors='replace')
x['backend_log_evidence']=[line for line in log.splitlines() if any(key in line for key in ['HummingIndexedExperts runs','Using NvFp4','Using NVFP4','MoE backend','Qwen4ExpPLEFp8EmbeddingMethod','FlashInferExperts [w=nvfp4','Model loading took','Memory after warmup'])][-20:]
if 'FlashInferExperts [w=nvfp4, a=nvfp4]' in log:
    x['actual_expert_backend']='FlashInferExperts [w=nvfp4, a=nvfp4], all 40 routed-expert layers'
    x['quantization']['activation_precision']='NVFP4 for routed experts (native W4A4 backend)'
if match:=re.search(r'Model loading took ([0-9.]+) GiB memory and ([0-9.]+) seconds',log):
    x['model_loading_memory_gib']=float(match[1]);x['model_loading_seconds']=float(match[2])
x['ngram_cpu_offload']=('weight_device=cpu, pinned=True' in log)
x['image_digest']='vllm/vllm-openai@'+x['container_platform_manifest']
x['model_loaded']=True
p.write_text(json.dumps(x,indent=2)+'\n')
pathlib.Path('checkpoints/engine.json').write_text(json.dumps(x,indent=2)+'\n')
PY
        echo 'Inference engine ready.'; exit 0
      fi
      owned_container || { echo 'Benchmark inference container is missing.' >&2; exit 1; }
      if [[ "$(docker inspect "$CONTAINER" --format '{{.State.Running}}')" != true ]]; then
        docker logs --tail 100 "$CONTAINER" >&2
        exit 1
      fi
      sleep 5
    done
    echo 'Engine readiness timeout; inspect logs/engine.log.' >&2; exit 1
    ;;
  stop)
    owned_container || { echo 'No matching benchmark-owned engine.'; exit 0; }
    docker stop --time 60 "$CONTAINER"
    docker logs "$CONTAINER" > logs/engine.log 2>&1
    ;;
  status)
    docker ps -a --filter "name=^${CONTAINER}$" --format '{{.Names}} {{.Status}} {{.Ports}}'
    curl --noproxy '*' --silent --max-time 3 "http://127.0.0.1:$PORT/health" || true
    ;;
  logs)
    owned_container || { echo 'No matching benchmark-owned engine.' >&2; exit 1; }
    docker logs -f --tail 80 "$CONTAINER"
    ;;
  *) echo 'Usage: ./engine.sh {start|wait|status|logs|stop}' >&2; exit 2 ;;
esac
