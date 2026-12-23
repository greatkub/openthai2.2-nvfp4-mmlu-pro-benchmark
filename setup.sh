#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
PROJECT_DIR="$PWD"
IMAGE='vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67'
MODEL_REPOSITORY='iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4'
MODEL_REVISION='bdd53243ed1491a4d93299df7e3c4d43bac3b0dc'
mkdir -p runtime/model runtime/cache runtime/home logs checkpoints provenance
[[ "$(uname -m)" == aarch64 ]] || { echo 'This frozen engine configuration targets ARM64 GB10.' >&2; exit 1; }
nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv,noheader | tee logs/gpu_setup.csv
nvidia-smi --query-gpu=name --format=csv,noheader | rg -q 'GB10' || { echo 'Expected NVIDIA GB10.' >&2; exit 1; }
docker info --format '{{.OSType}}/{{.Architecture}}' > logs/docker_platform.txt
docker pull --platform linux/arm64 "$IMAGE" > logs/image_pull.log 2>&1
docker image inspect "$IMAGE" > logs/image_inspect.json

# An already-running download is left intact. It uses the same pinned snapshot.
while [[ "$(docker inspect openthai-mmlu-download --format '{{.State.Running}}' 2>/dev/null || true)" == true ]]; do
  echo 'Waiting for the existing benchmark model download ...'
  sleep 15
done

# Normalize ownership only inside this project's runtime tree (an initial
# interactive download may have used the container's root UID).
docker run --rm --network none --entrypoint chown \
  -v "$PROJECT_DIR/runtime:/runtime" "$IMAGE" \
  -R "$(id -u):$(id -g)" /runtime

if [[ ! -s runtime/model/WEIGHTS_VERIFIED.json ]]; then
  docker run --rm --name openthai-mmlu-download \
    --label "org.openthai-mmlu.project=$PROJECT_DIR" \
    --user "$(id -u):$(id -g)" --entrypoint python3 \
    -e HOME=/runtime/home -e HF_HOME=/runtime/cache/huggingface \
    -v "$PROJECT_DIR/runtime:/runtime" \
    "$IMAGE" -c 'from huggingface_hub import snapshot_download; print(snapshot_download("iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4", revision="bdd53243ed1491a4d93299df7e3c4d43bac3b0dc", local_dir="/runtime/model", max_workers=4))' \
    > logs/model_download.log 2>&1
fi

python3 - <<'PY'
import hashlib,json,os,pathlib,datetime
root=pathlib.Path('runtime/model').resolve()
manifest=pathlib.Path('provenance/model_files_manifest.json')
entries=json.loads(manifest.read_text())
files=[]
for entry in entries:
    if entry['type']!='file': continue
    path=(root/entry['path']).resolve()
    assert path.is_relative_to(root), 'Unsafe snapshot path'
    expected_size=entry['size']
    assert path.stat().st_size==expected_size, f'Size mismatch: {path.name}'
    if entry.get('lfs'):
        digest=hashlib.sha256();expected=entry['lfs']['oid'];method='sha256'
    else:
        digest=hashlib.sha1();digest.update(f'blob {expected_size}\0'.encode());expected=entry['oid'];method='git_blob_sha1'
    with path.open('rb') as file:
        for chunk in iter(lambda:file.read(8*1024*1024), b''):digest.update(chunk)
        if path.name.endswith('.safetensors') and hasattr(os,'posix_fadvise'):
            os.posix_fadvise(file.fileno(),0,0,os.POSIX_FADV_DONTNEED)
    assert digest.hexdigest()==expected, f'Integrity mismatch: {path.name}'
    stat=path.stat()
    files.append({'path':entry['path'],'bytes':stat.st_size,'mtime_ns':stat.st_mtime_ns,'hash_method':method,'hash':expected})
    print('Verified',entry['path'],flush=True)
verified={'repository':'iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4','revision':'bdd53243ed1491a4d93299df7e3c4d43bac3b0dc','verified':True,'weight_files':sum(x['path'].endswith('.safetensors') for x in files),'verified_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'files':files}
assert verified['weight_files']==12
(root/'WEIGHTS_VERIFIED.json').write_text(json.dumps(verified,indent=2)+'\n')
pathlib.Path('provenance/model_integrity.json').write_text(json.dumps(verified,indent=2)+'\n')
PY

if [[ -x setup_client.sh ]]; then ./setup_client.sh; fi
echo 'Setup complete. The checkpoint is pinned and its published file hashes match.'
echo 'Start the isolated loopback engine with ./engine.sh start && ./engine.sh wait'
