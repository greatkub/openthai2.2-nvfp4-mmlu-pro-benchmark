#!/usr/bin/env node
// Rebuild the editable evidence workbook from generate_report.py's JSON snapshot.
import fs from 'node:fs/promises';
import path from 'node:path';
import { FileBlob, SpreadsheetFile, Workbook } from '@oai/artifact-tool';

const inputPath=path.resolve(process.argv[2]);
const outputPath=path.resolve(process.argv[3]);
const data=JSON.parse(await fs.readFile(inputPath,'utf8'));
const s=data.summary;
const stage=message=>console.error(`[report-workbook] ${message}`);
stage(`phase=${s.phase}; records=${data.predictions.length}`);
const wb=Workbook.create({defaultFont:'Helvetica Neue'});
const summary=wb.worksheets.add('Summary');
const readme=wb.worksheets.add('Read me');
const categories=wb.worksheets.add('Categories');
const calibration=wb.worksheets.add('Calibration');
const performance=wb.worksheets.add('Performance');
const predictions=wb.worksheets.add('Predictions');
const run=wb.worksheets.add('Run');
const theme={ink:'#153E52',rule:'#AFC5CF',band:'#EBF0F3',muted:'#657B87'};

function label(v){
  if(v===undefined || v===null) return null;
  if(typeof v==='object') return JSON.stringify(v);
  return v;
}
function safeText(v){
  if(typeof v==='string' && /^[\t\r\n ]*[=+\-@]/.test(v)) return "'"+v;
  return v;
}
function displayText(v){
  if(typeof v!=='string')return v;
  // XML 1.0 cannot store these source controls directly. Keep a visible,
  // reversible display representation; original data and prompts stay intact.
  return v.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g,ch=>'\\u'+ch.charCodeAt(0).toString(16).padStart(4,'0'));
}
function col(index){
  let out='',n=index+1;
  while(n){n--;out=String.fromCharCode(65+n%26)+out;n=Math.floor(n/26);}
  return out;
}
function working(sheet,title,last='G',lastRow=40){
  sheet.showGridLines=false;
  sheet.getRange(`A1:${last}${lastRow}`).format.font={name:'Helvetica Neue',size:10,color:'#1F2933'};
  sheet.getRange(`B2:${last}2`).format.borders={bottom:{style:'thin',color:theme.rule}};
  sheet.getRange('B2').values=[[title]];
  sheet.getRange('B2').format.font={name:'Helvetica Neue',size:14,bold:true,color:theme.ink};
  sheet.getRange('B3').values=[[sheet.name]];
  sheet.getRange('B3').format.font.color=theme.muted;
  sheet.getRange(`B5:${last}${lastRow}`).format.verticalAlignment='center';
  sheet.getRange(`B5:${last}${lastRow}`).format.rowHeight=16;
  sheet.getRange(`A1:A${lastRow}`).format.columnWidth=2;
  sheet.getRange(`A5`).values=[['x']];
  sheet.getRange(`A5`).format.font.color=theme.rule;
}
function header(sheet,range){
  const r=sheet.getRange(range);
  r.format.fill=theme.band;
  r.format.font.bold=true;
  r.format.horizontalAlignment='center';
  r.format.wrapText=true;
  r.format.rowHeight=30;
}
function flatten(obj,prefix=''){
  const out=[];
  for(const [k,v] of Object.entries(obj || {})){
    const key=prefix?`${prefix}.${k}`:k;
    if(v && typeof v==='object' && !Array.isArray(v)) out.push(...flatten(v,key));
    else out.push([key,label(v)]);
  }
  return out;
}

working(run,'Run evidence','D',Math.max(140,flatten(data.environment).length+flatten(data.provenance).length+flatten(data.config).length+flatten(data.engine).length+flatten(data.validation).length+flatten(data.reproducibility_audit).length+110));
run.getRange('B5:C5').values=[['Measured field','Recorded value']];header(run,'B5:C5');
const runRows=[
 ['Phase',s.phase],['Execution status',s.source_execution_status||s.status],['Expected questions',s.expected_questions],
 ['Evaluated questions',s.evaluated_questions],['Failed questions',s.failed_questions],
 ['Strict correct',s.strict_correct],['Official correct',s.official_correct],
 ['Invalid answers',s.invalid_answers],['Truncated answers',s.truncated_answers],
 ['Evaluation elapsed seconds (generation included)',s.elapsed_seconds],['Output tokens/s',s.output_tokens_per_second],
 ['Input tokens/s',s.input_tokens_per_second],['Peak unified memory bytes',s.peak_unified_memory_bytes],
 ['Mean GPU utilization (%)',s.mean_gpu_utilization ?? s.mean_gpu_utilization_percent],
 ['Protocol validation',s.validation_passed?1:0],['Generated tokens',s.completion_tokens],['Logical prompt tokens',s.prompt_tokens],
 ['Generated at (Asia/Bangkok)',`Asia/Bangkok: ${data.generated_at}`],
 ['Score denominator',s.score_denominator],['Report consistency',data.report_consistency_checks.length?0:1],
 ['Pipeline wall seconds',data.pipeline_timing?.wall_seconds],
 ['New inference active seconds',s.new_inference_active_seconds],
 ['Reused quick phase seconds',s.reused_quick_elapsed_seconds],
 ['Selected concurrency',data.calibration?.selected_concurrency],
 ['Pipeline time measurement end',data.pipeline_timing?.measurement_end?`Recorded: ${data.pipeline_timing.measurement_end}`:null],
 ['Pipeline wall time definition',data.pipeline_timing?.definition],
 ['Original epsilon-denominator score',s.official_original_epsilon_score],
 ['Mean request latency seconds',s.average_latency_seconds],
 ['Strict accuracy (precise)',s.strict_accuracy],['Reference accuracy (precise)',s.official_accuracy]
];
run.getRange(`B6:C${runRows.length+5}`).values=runRows.map(r=>r.map(label));
run.getRange('C6:C23').format.horizontalAlignment='right';
run.getRange('C8:C19').setNumberFormat('#,##0.0000');
run.getRange('C8:C14').setNumberFormat('#,##0');
run.getRange('C18').setNumberFormat('#,##0');
run.getRange('C21:C22').setNumberFormat('#,##0');
run.getRange('C32').setNumberFormat('0.00000000000000%');
run.getRange('C34:C35').setNumberFormat('0.00000000000000%');
let rr=38;
for(const [title,obj] of [['Environment',data.environment],['Provenance',data.provenance],['Engine',data.engine],['Pipeline timing',data.pipeline_timing],['Calibration source',{selected_concurrency:data.calibration?.selected_concurrency,source_file:data.calibration?.source_file,source_sha256:data.calibration?.source_sha256}],['Reproducibility audit',data.reproducibility_audit],['Configuration',data.config],['Validation',data.validation]]){
  run.getRange(`B${rr}:C${rr}`).values=[[title,'']];header(run,`B${rr}:C${rr}`);
  run.getRange(`A${rr}`).values=[['x']];
  rr++;
  const rows=flatten(obj);
  if(rows.length){run.getRange(`B${rr}:C${rr+rows.length-1}`).values=rows.map(r=>r.map(v=>safeText(label(v))));rr+=rows.length;}
  rr+=2;
}
run.getRange(`B${rr}:C${rr}`).values=[['Official reference','Link']];header(run,`B${rr}:C${rr}`);rr++;
for(const [title,url] of data.references){
  run.getRange(`B${rr}`).values=[[title]];
  run.getRange(`C${rr}`).formulas=[[`=HYPERLINK("${url}","${title}")`]];
  run.getRange(`C${rr}`).format.font={color:'#205E7A',underline:'single'};
  rr++;
}
run.getRange(`B5:B${rr}`).format.columnWidth=43;
run.getRange(`C5:C${rr}`).format.columnWidth=100;
run.getRange(`B24:C${rr}`).format.wrapText=true;
run.getRange(`B24:C${rr}`).format.autofitRows();
run.freezePanes.freezeRows(5);
run.freezePanes.freezeColumns(2);

working(summary,'OpenThai 2.2 NVFP4 MMLU-Pro','G',34);
summary.getRange('B5:C5').values=[['Metric','Measured result']];header(summary,'B5:C5');
const summaryLabels=[
 'Benchmark status','Phase','Source execution status','Expected questions','Evaluated questions',
 'Strict correct','Incorrect or unattempted','Strict accuracy','Official correct','Official-style accuracy',
 'Unresolved failures','Invalid answers','Truncated answers','Evaluation elapsed (h:mm:ss)','Output tokens/s',
 'Logical input tokens/s','Peak system memory (GiB)','Mean GPU utilization (%)','Generated tokens',
 'Score denominator','Running strict accuracy','Unattempted questions',
 'Batch concurrency (up to)','Process wall time (h:mm:ss)','New inference (h:mm:ss)','Reused quick (h:mm:ss)','Mean request latency (s)',
 'Logical prompt tokens'
];
summary.getRange(`B6:B${summaryLabels.length+5}`).values=summaryLabels.map(v=>[v]);
const sumFormulas=[
 '=IF(Run!C25=0,"INCOMPLETE",IF(Run!C7="RUNNING","RUNNING",IF(AND(Run!C7="COMPLETE",Run!C8>0,Run!C9=Run!C8,Run!C10=0,Run!C20=1,COUNT(Run!C11:Run!C12)=2),"COMPLETE","INCOMPLETE")))',
 '=Run!C6','=Run!C7','=Run!C8','=Run!C9',
 '=IF(COUNT(Run!C11)=0,"n.a.",Run!C11)',
 '=IF(COUNT(Run!C11)=0,"n.a.",Run!C8-Run!C11)',
 '=IF(OR(Run!C9=0,Run!C24=0,COUNT(Run!C11)=0),"n.a.",Run!C11/Run!C24)',
 '=IF(COUNT(Run!C12)=0,"n.a.",Run!C12)',
 '=IF(OR(Run!C9=0,Run!C24=0,COUNT(Run!C12)=0),"n.a.",Run!C12/Run!C24)',
 '=Run!C10',
 '=IF(COUNT(Run!C13)=0,"n.a.",Run!C13)',
 '=IF(COUNT(Run!C14)=0,"n.a.",Run!C14)',
 '=IF(COUNT(Run!C15)=0,"n.a.",Run!C15/86400)',
 '=IF(COUNT(Run!C16)=0,"n.a.",Run!C16)',
 '=IF(COUNT(Run!C17)=0,"n.a.",Run!C17)',
 '=IF(COUNT(Run!C18)=0,"n.a.",Run!C18/1073741824)',
 '=IF(COUNT(Run!C19)=0,"n.a.",Run!C19)',
 '=IF(COUNT(Run!C21)=0,"n.a.",Run!C21)','=Run!C24',
 '=IF(OR(Run!C9=0,COUNT(Run!C11)=0),"n.a.",Run!C11/Run!C9)',
 '=Run!C8-Run!C9-Run!C10',
 '=IF(COUNT(Run!C29)=0,"n.a.",Run!C29)',
 '=IF(COUNT(Run!C26)=0,"n.a.",Run!C26/86400)',
 '=IF(COUNT(Run!C27)=0,"n.a.",Run!C27/86400)',
 '=IF(COUNT(Run!C28)=0,"n.a.",Run!C28/86400)',
 '=IF(COUNT(Run!C33)=0,"n.a.",Run!C33)',
 '=IF(COUNT(Run!C22)=0,"n.a.",Run!C22)'
];
summary.getRange(`C6:C${sumFormulas.length+5}`).formulas=sumFormulas.map(v=>[v]);
summary.getRange('B5:B33').format.columnWidth=36;
summary.getRange('C5:C33').format.columnWidth=28;
summary.getRange('C6:C33').format.horizontalAlignment='right';
summary.getRange('C6').format.horizontalAlignment='center';
summary.getRange('C6').format.font.bold=true;
summary.getRange('C9:C12').setNumberFormat('#,##0');
summary.getRange('C14').setNumberFormat('#,##0');
summary.getRange('C13').setNumberFormat('0.00%');
summary.getRange('C15').setNumberFormat('0.00%');
summary.getRange('C16:C18').setNumberFormat('#,##0');
summary.getRange('C19').setNumberFormat('[h]:mm:ss');
summary.getRange('C20:C23').setNumberFormat('#,##0.00');
summary.getRange('C23').setNumberFormat('0.00"%"');
summary.getRange('C26').setNumberFormat('0.00%');
summary.getRange('C25').setNumberFormat('#,##0');
summary.getRange('C27').setNumberFormat('#,##0');
summary.getRange('C28').setNumberFormat('#,##0');
summary.getRange('C29:C31').setNumberFormat('[h]:mm:ss');
summary.getRange('C32').setNumberFormat('0.00');
summary.getRange('C24').setNumberFormat('#,##0');
summary.getRange('C33').setNumberFormat('#,##0');
summary.getRange('C6').conditionalFormats.addCustom('=C6="INCOMPLETE"',{fill:'#FEF3C7',font:{color:'#854D0E'}});
summary.getRange('C6').conditionalFormats.addCustom('=C6="RUNNING"',{fill:'#DBEAFE',font:{color:'#1D4ED8'}});
summary.getRange('C6').conditionalFormats.addCustom('=C6="COMPLETE"',{fill:theme.band,font:{color:theme.ink}});
const notes=[
 ['F6','Start here, then open the Read me tab.'],
 ['F8','Incomplete scores are lower bounds over planned questions.'],
 ['F10','Status reflects execution completeness and validation.'],
 ['F12','Accuracy uses recorded correct/total counts.'],
 ['F14','Strict scoring counts unparseable answers incorrect.'],
 ['F16','Official-style score includes recorded fallback logic.'],
 ['F18','System memory includes other workloads; excludes reclaimable cache.'],
 ['F20','Full valid result requires all 12,032 questions.'],
 ['F22','Raw bytes and precise scores are preserved on Run.'],
 ['F24','Pipeline wall time ends at snapshot while running.'],
 ['F26','Evaluation elapsed includes generation and quick reuse.'],
 ['F28','Throughput uses new requests and their active seconds.'],
 ['F30','ETA can change with subject mix and response length.']
];
for(const [addr,text] of notes){summary.getRange(addr).values=[[text]];}
if(data.reproducibility_audit?.shared_question_count!=null){
 const audit=data.reproducibility_audit;
 summary.getRange('F32').values=[[`c${(audit.compared_concurrency||[]).join('/c')}: ${audit.different_parsed_answers}/${audit.shared_question_count} parsed choices changed; cause unproven.`]];
 summary.getRange('F33').values=[['Score applies to the selected concurrency and engine.']];
}
summary.getRange('E5:E24').format.columnWidth=3;
summary.getRange('F5:F33').format.columnWidth=60;

working(readme,'How to read these results | วิธีอ่านผล','C',39);
readme.getRange('B5:C39').format.font={name:'Garuda',size:10};
readme.getRange('B5:B39').format.columnWidth=34;
readme.getRange('C5:C39').format.columnWidth=120;
readme.getRange('B5:C5').values=[['Worksheet','Use it for / ใช้ดูอะไร']];header(readme,'B5:C5');
const uses=[
 ['Summary','Start with this phase’s scores, exact counts and human-unit performance.\nเริ่มจากคะแนน จำนวนข้อ และประสิทธิภาพของเฟสนี้'],
 ['Categories','Compare each subject using its own number of questions.\nเทียบผลรายวิชาพร้อมจำนวนข้อสอบของแต่ละวิชา'],
 ['Calibration','Review the measured concurrency trials and selection.\nดูผลทดลองที่ใช้เลือกจำนวนคำขอพร้อมกันจากความเร็วและความเสถียร'],
 ['Performance','Inspect timestamped telemetry; input counts include cached prompts.\nตรวจตัววัดตามเวลา โดยจำนวนโทเคนขาเข้ารวมพรอมป์ต์ที่ใช้แคช'],
 ['Predictions','Inspect each question, options, gold choice and full model response, alongside the score and flags.\nตรวจโจทย์ ตัวเลือก เฉลย คำตอบเต็ม คะแนน และสถานะของแต่ละข้อ'],
 ['Run','Find exact values, raw units and pinned provenance.\nดูค่าละเอียด หน่วยดิบ และรุ่นแหล่งข้อมูลที่ตรึงไว้']
];
for(let i=0;i<uses.length;i++){
 const r=i+6,[name,text]=uses[i];
 readme.getRange(`B${r}`).formulas=[[`=HYPERLINK("#'${name}'!${name==='Predictions'?'A1':'B2'}","${name}")`]];
 readme.getRange(`B${r}`).format.font={name:'Garuda',size:10,color:'#205E7A',underline:'single'};
 readme.getRange(`C${r}`).values=[[text]];
}
readme.getRange('B13:C13').values=[['This report / รายงานนี้',`Phase: ${s.phase}; benchmark status: ${s.status}. Source execution status alone covers execution; report status also checks validation and saved-record consistency.\nสถานะการรันดิบระบุความครบถ้วนของการประมวลผล ส่วนสถานะรายงานตรวจวิธีทดสอบและความสอดคล้องของข้อมูลด้วย`]];
readme.getRange('B14:C14').values=[['Metric reading','Interpretation / วิธีอ่าน']];header(readme,'B14:C14');
for(let i=0;i<data.reader_guide.sections.length;i++){
 const section=data.reader_guide.sections[i],r=i+15;
 readme.getRange(`B${r}:C${r}`).values=[[`${section.title_en}\n${section.title_th}`,`${section.en}\n${section.th}`]];
 readme.getRange(`B${r}`).format.font.bold=true;
}
readme.getRange('B25:C25').values=[['Further reading','Repository-root path / เส้นทางจากโฟลเดอร์โครงการ']];header(readme,'B25:C25');
for(let i=0;i<data.reader_guide.documents.length;i++){
 const item=data.reader_guide.documents[i],r=i+26;
 readme.getRange(`B${r}:C${r}`).values=[[item.label,item.path]];
}
readme.getRange('B31').values=[['Benchmark design source']];
readme.getRange('C31').formulas=[['=HYPERLINK("https://arxiv.org/abs/2406.01574","MMLU-Pro original paper")']];
readme.getRange('B32').values=[['Question source']];
readme.getRange('C32').formulas=[['=HYPERLINK("https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro","Official MMLU-Pro dataset")']];
readme.getRange('C31:C32').format.font={name:'Garuda',size:10,color:'#205E7A',underline:'single'};
readme.getRange('B34:C34').values=[['Precision / ความละเอียด','Summary uses two decimals and durations. Run, JSON and the technical report preserve exact counts and precise scores.\nSummary ใช้สองทศนิยมและเวลาอ่านง่าย ส่วน Run, JSON และภาคผนวกเก็บค่าละเอียด']];
readme.getRange('B35:C35').values=[['Unmeasured / ไม่ได้วัด','Latency percentiles and time to first token (TTFT) were not measured.\nไม่ได้วัดเปอร์เซ็นไทล์เวลาแฝงหรือเวลาถึงโทเคนแรก']];
readme.getRange('B36').values=[['Open full question / response']];
readme.getRange('C36').formulas=[['=HYPERLINK("#\'Predictions\'!O1","Jump to question, options, gold choice and response (O:R)")']];
readme.getRange('C36').format.font={name:'Garuda',size:10,color:'#205E7A',underline:'single'};
readme.getRange('B37:C37').values=[['Read full cell text / อ่านข้อความเต็ม','Rows are compact for display. Expand a row or the formula bar to read full stored text; display clipping is separate from the model’s truncated flag.\nแถวแสดงผลแบบย่อ ขยายแถวหรือแถบสูตรเพื่ออ่านข้อความที่เก็บไว้ครบ การตัดข้อความบนหน้าจอแยกจากสถานะ truncated ของโมเดล']];
readme.getRange('B38:C38').values=[['Source control characters','Nonprinting XML-illegal source controls use visible \\uXXXX display escapes in Excel. Original dataset, model-input prompts and stored outputs are unchanged.\nอักขระควบคุมที่ XML เก็บตรง ๆ ไม่ได้จะแสดงเป็น \\uXXXX ใน Excel เท่านั้น ชุดข้อมูล พรอมป์ต์ และผลดิบไม่เปลี่ยน']];
readme.getRange('B5:C38').format.wrapText=true;
readme.getRange('B6:C38').format.autofitRows();
for(const r of [14,25])readme.getRange(`A${r}`).values=[['x']];

const categoryHeaders=['Category','Expected','Evaluated','Strict correct','Official correct','Failures','Invalid','Truncated','Strict accuracy','Official accuracy'];
working(categories,'Accuracy by subject','K',Math.max(22,data.categories.length+7));
categories.getRange('B5:K5').values=[categoryHeaders];header(categories,'B5:K5');
data.categories.forEach((r,i)=>{
  const row=i+6;
  categories.getRange(`B${row}:I${row}`).values=[[r.category,r.expected_questions,r.evaluated_questions,r.strict_correct,r.official_correct,r.failed_questions,r.invalid_answers,r.truncated_answers].map(label)];
  categories.getRange(`J${row}:K${row}`).formulas=[[
    `=IF(OR(D${row}=0,C${row}=0,COUNT(E${row})=0),"n.a.",E${row}/C${row})`,
    `=IF(OR(D${row}=0,C${row}=0,COUNT(F${row})=0),"n.a.",F${row}/C${row})`
  ]];
});
const ce=data.categories.length+5;
categories.getRange(`B5:B${ce}`).format.columnWidth=24;
categories.getRange(`C5:I${ce}`).format.columnWidth=15;
categories.getRange(`J5:K${ce}`).format.columnWidth=23;
categories.getRange(`C6:K${ce}`).format.horizontalAlignment='right';
categories.getRange(`C6:I${ce}`).setNumberFormat('#,##0');
categories.getRange(`J6:K${ce}`).setNumberFormat('0.00%');
categories.freezePanes.freezeRows(5);categories.freezePanes.freezeColumns(2);

const calibrationTrials=data.calibration?.trials||[];
working(calibration,'Concurrency calibration','L',Math.max(20,calibrationTrials.length+10));
calibration.getRange('B5:L5').values=[['Requested c','Effective c','Stable','Output tokens/s','Input tokens/s','Mean latency (s)','Peak host memory (GiB)','Failed attempts','Unresolved failures','Truncated','Skipped reason']];
header(calibration,'B5:L5');
for(let i=0;i<calibrationTrials.length;i++){
 const trial=calibrationTrials[i];
 const row=[trial.requested_concurrency,trial.effective_concurrency,trial.stable===true?'Yes':trial.stable===false?'No':null,
  trial.output_tokens_per_second,trial.input_tokens_per_second,trial.average_latency_seconds,
  trial.peak_unified_memory_bytes==null?null:trial.peak_unified_memory_bytes/1073741824,
  trial.failed_attempts,trial.unresolved_failures,trial.truncated_answers,trial.skipped];
 calibration.getRangeByIndexes(i+5,1,1,row.length).values=[row.map(label)];
}
const calEnd=Math.max(6,calibrationTrials.length+5);
calibration.getRange(`B5:K${calEnd}`).format.columnWidth=19;
calibration.getRange(`L5:L${calEnd}`).format.columnWidth=65;
calibration.getRange(`E6:H${calEnd}`).setNumberFormat('#,##0.00');
calibration.getRange(`B6:K${calEnd}`).format.horizontalAlignment='right';
calibration.getRange(`D6:D${calEnd}`).format.horizontalAlignment='center';
calibration.getRange(`L6:L${calEnd}`).format.wrapText=true;
calibration.getRange(`B5:L5`).format.rowHeight=45;
if(!calibrationTrials.length)calibration.getRange('B7').values=[['Calibration trials have not been recorded yet.']];
calibration.getRange(`B${calEnd+3}`).values=[['Prefix caching is enabled. Later repeated trials can use a warm cache.']];
calibration.getRange(`B${calEnd+4}`).values=[['Client batches contain up to the selected concurrency; occupancy falls as requests finish.']];
calibration.freezePanes.freezeRows(5);calibration.freezePanes.freezeColumns(2);

const perfRows=data.performance||[];
const perfKeys=perfRows.length?Object.keys(perfRows[0]):['phase','concurrency','elapsed_seconds','output_tokens_per_second','input_tokens_per_second','average_latency_seconds','peak_unified_memory_bytes','mean_gpu_utilization','failed_requests','truncated_responses'];
working(performance,'Measured performance','P',Math.max(15,perfRows.length+5));
const perfEnd=col(perfKeys.length);
performance.getRange(`B5:${perfEnd}5`).values=[perfKeys.map(k=>k==='timestamp'?'timestamp (UTC)':k)];header(performance,`B5:${perfEnd}5`);
for(let i=0;i<perfRows.length;i++){
 const vals=perfKeys.map(k=>{
  const v=perfRows[i][k];
  if(v===''||v==null)return null;
  if(k==='timestamp')return new Date(v);
  return /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(v)?Number(v):safeText(v);
 });
 performance.getRangeByIndexes(i+5,1,1,vals.length).values=[vals];
}
performance.getRange(`B5:${perfEnd}${Math.max(6,perfRows.length+5)}`).format.columnWidth=23;
performance.getRange(`B5:${perfEnd}5`).format.rowHeight=44;
const timeIndex=perfKeys.indexOf('timestamp');
if(timeIndex>=0&&perfRows.length){
 const timeCol=col(timeIndex+1);
 performance.getRange(`${timeCol}6:${timeCol}${perfRows.length+5}`).setNumberFormat('yyyy-mm-dd hh:mm:ss');
 performance.getRange(`${timeCol}5:${timeCol}${perfRows.length+5}`).format.columnWidth=25;
}
if(perfRows.length===0)performance.getRange('B7').values=[['No performance measurements recorded.']];
performance.freezePanes.freezeRows(5);performance.freezePanes.freezeColumns(2);

const predKeys=['question_id','category','status','answer_index','prediction','official_prediction','strict_correct','official_correct','invalid','truncated','prompt_tokens','completion_tokens','latency_seconds','attempts','question','options_text','gold_answer','response'];
stage('writing prediction cells');
predictions.showGridLines=true;
const pe=col(predKeys.length-1);
predictions.getRange(`A1:${pe}1`).values=[predKeys];header(predictions,`A1:${pe}1`);
const rows=data.predictions||[];
const textCellMax={question:0,options_text:0,gold_answer:0,response:0};
for(const row of rows){
 for(const key of Object.keys(textCellMax)){
  const value=displayText(row[key]);
  if(value!=null){textCellMax[key]=Math.max(textCellMax[key],String(value).length);if(String(value).length>32767)throw new Error(`Full ${key} exceeds the Excel cell limit for question ${row.question_id}`);}
 }
}
for(let offset=0;offset<rows.length;offset+=100){
 const batch=rows.slice(offset,offset+100).map(r=>predKeys.map(k=>safeText(label(textCellMax.hasOwnProperty(k)?displayText(r[k]):r[k]))));
 predictions.getRangeByIndexes(offset+1,0,batch.length,predKeys.length).values=batch;
 if(offset%2000===0)stage(`prediction cells ${Math.min(rows.length,offset+100)}/${rows.length}`);
}
const lastPred=Math.max(2,rows.length+1);
predictions.getRange(`A1:${pe}${lastPred}`).format.font={name:'Helvetica Neue',size:10};
predictions.getRange(`A1:${pe}${lastPred}`).format.columnWidth=18;
predictions.getRange(`A1:A${lastPred}`).format.columnWidth=18;
predictions.getRange(`B1:B${lastPred}`).format.columnWidth=25;
predictions.getRange(`G2:N${lastPred}`).format.horizontalAlignment='right';
predictions.getRange(`M2:M${lastPred}`).setNumberFormat('0.0000');
predictions.getRange(`A2:${pe}${lastPred}`).format.rowHeight=52;
predictions.getRange(`O1:P${lastPred}`).format.columnWidth=80;
predictions.getRange(`Q1:Q${lastPred}`).format.columnWidth=14;
predictions.getRange(`R1:R${lastPred}`).format.columnWidth=100;
predictions.getRange(`O2:R${lastPred}`).format.wrapText=true;
predictions.getRange(`O2:R${lastPred}`).format.verticalAlignment='top';
stage('formatting prediction table');
if(rows.length){const t=predictions.tables.add(`A1:${pe}${lastPred}`,true,'PredictionsTable');t.showFilterButton=true;}
// Reapply explicit cell styling after native table styling to retain contrast.
predictions.getRange(`A1:${pe}1`).format.fill=theme.ink;
predictions.getRange(`A1:${pe}1`).format.font={name:'Helvetica Neue',size:10,bold:true,color:'#FFFFFF'};
predictions.freezePanes.freezeRows(1);predictions.freezePanes.freezeColumns(2);

stage('recalculating');
wb.recalculate();
wb.worksheets.setActiveWorksheet('Summary');
stage('inspecting formulas');
const scan=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:20},maxChars:3000});
const probe=await wb.inspect({kind:'table',range:'Summary!B5:C24',include:'values,formulas',tableMaxRows:20,tableMaxCols:2,maxChars:5000});
await fs.mkdir(path.dirname(outputPath),{recursive:true});
stage('exporting XLSX');
await (await SpreadsheetFile.exportXlsx(wb)).save(outputPath);
stage('reopening saved XLSX');
const reopened=await SpreadsheetFile.importXlsx(await FileBlob.load(outputPath));
const savedStatus=reopened.worksheets.getItem('Summary').getRange('C6').values[0][0];
if(savedStatus!==s.status) throw new Error(`Saved benchmark status ${savedStatus} differs from report ${s.status}`);
const savedStrict=reopened.worksheets.getItem('Summary').getRange('C13').values[0][0];
const savedOfficial=reopened.worksheets.getItem('Summary').getRange('C15').values[0][0];
if(s.strict_accuracy!=null&&Math.abs(savedStrict-s.strict_accuracy)>1e-12)throw new Error('Saved strict score does not match recorded counts');
if(s.official_accuracy!=null&&Math.abs(savedOfficial-s.official_accuracy)>1e-12)throw new Error('Saved official score does not match recorded counts');
if(rows.length){
 const savedPredictions=reopened.worksheets.getItem('Predictions');
 const controlIndex=rows.findIndex(r=>Object.keys(textCellMax).some(k=>typeof r[k]==='string'&&/[\x00-\x08\x0B\x0C\x0E-\x1F]/.test(r[k])));
 for(const index of [...new Set([0,Math.floor(rows.length/2),rows.length-1,controlIndex].filter(i=>i>=0))]){
  const saved=savedPredictions.getRange(`O${index+2}:R${index+2}`).values[0];
  const expected=['question','options_text','gold_answer','response'].map(k=>safeText(label(displayText(rows[index][k]))));
  for(let j=0;j<expected.length;j++)if(saved[j]!==expected[j])throw new Error(`Saved full text differs for ${predKeys[14+j]} at question ${rows[index].question_id}`);
 }
}
const testRun=reopened.worksheets.getItem('Run');
for(const [addr,val] of [['C6','quick'],['C7','COMPLETE'],['C8',4],['C9',4],['C10',0],['C11',3],['C12',4],['C20',1],['C24',4],['C25',1]])testRun.getRange(addr).values=[[val]];
reopened.recalculate();
const testSummary=reopened.worksheets.getItem('Summary');
if(testSummary.getRange('C13').values[0][0]!==3/4||testSummary.getRange('C15').values[0][0]!==1)throw new Error('Strict and official scores do not retain their distinct recorded numerators');
testRun.getRange('C11:C12').values=[[0],[0]];reopened.recalculate();
if(testSummary.getRange('C6').values[0][0]!=='COMPLETE')throw new Error('Execution completeness must be independent of accuracy');
testRun.getRange('C9').values=[[3]];reopened.recalculate();
if(testSummary.getRange('C6').values[0][0]!=='INCOMPLETE')throw new Error('A missing response must keep execution incomplete');
testRun.getRange('C9').values=[[4]];testRun.getRange('C10').values=[[1]];reopened.recalculate();
if(testSummary.getRange('C6').values[0][0]!=='INCOMPLETE')throw new Error('An unresolved infrastructure failure must keep execution incomplete');
testRun.getRange('C10').values=[[0]];testRun.getRange('C20').values=[[0]];reopened.recalculate();
if(testSummary.getRange('C6').values[0][0]!=='INCOMPLETE')throw new Error('Incomplete protocol validation must remain visible');
testRun.getRange('C20').values=[[1]];testRun.getRange('C25').values=[[0]];reopened.recalculate();
if(testSummary.getRange('C6').values[0][0]!=='INCOMPLETE')throw new Error('Inconsistent report evidence must remain visible');
testRun.getRange('C25').values=[[1]];testRun.getRange('C7').values=[['RUNNING']];testRun.getRange('C9').values=[[3]];reopened.recalculate();
if(testSummary.getRange('C6').values[0][0]!=='RUNNING')throw new Error('An active partial run must retain its running status');
// Test mutations are never saved.
const previews=path.resolve(path.dirname(outputPath),'../../../work/reporting_previews');
stage('rendering previews');
await fs.mkdir(previews,{recursive:true});
const renderRanges={Summary:'B2:F33','Read me':'B2:C13',Categories:`B2:K${Math.min(ce,20)}`,Calibration:`B2:L${Math.min(calEnd+4,18)}`,Performance:`B2:${perfEnd}${Math.min(Math.max(8,perfRows.length+5),15)}`,Predictions:`A1:N${Math.min(lastPred,5)}`,Run:'B2:C35'};
for(const [sheetName,range] of Object.entries(renderRanges)){
 try{const im=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(path.join(previews,`${sheetName.toLowerCase()}.png`),new Uint8Array(await im.arrayBuffer()));}
 catch(e){console.error(`Preview ${sheetName}: ${e.message}`);}
}
for(const [name,range] of [['read-me-guide','B14:C23'],['read-me-sources','B25:C38']]){
 const im=await wb.render({sheetName:'Read me',range,scale:1,format:'png'});
 await fs.writeFile(path.join(previews,`${name}.png`),new Uint8Array(await im.arrayBuffer()));
}
if(rows.length){const im=await wb.render({sheetName:'Predictions',range:`O1:R${Math.min(lastPred,4)}`,scale:1,format:'png'});await fs.writeFile(path.join(previews,'predictions-text.png'),new Uint8Array(await im.arrayBuffer()));}
await fs.writeFile(path.join(previews,'workbook_checks.json'),JSON.stringify({savedStatus,savedStrict,savedOfficial,predictionRows:rows.length,textCellMax,fullTextSpotChecks:'first/middle/last verified',scan:scan.ndjson,summary:probe.ndjson,scoreAndCompletenessChecks:'verified'},null,2));
try {await fs.rename(outputPath+'.inspect.ndjson',path.join(previews,'saved_workbook.inspect.ndjson'));} catch {}
console.log(JSON.stringify({output:outputPath,status:savedStatus,rows:rows.length,scoreAndCompletenessChecks:'verified'}));
