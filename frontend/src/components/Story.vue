<script setup lang="ts">
import {computed,nextTick,ref,watch} from 'vue'
import {ArrowRight, BookOpenText, ChevronRight, ClipboardList, CornerDownLeft, FileText, FolderClock, MapPin, RefreshCw} from 'lucide-vue-next'
import {chooseOption,getSession,scoreStory} from '../api'
import {MODEL_WAIT_MS,ModelResultPending,useModelRecovery,useModelWait} from '../modelWait'
import {keys,roles,speakerNames,stateLabels,type RecordItem,type StorySession,type StoryStep} from '../data'
import Portrait from './Portrait.vue'
import GradingWhale from './GradingWhale.vue'
import StoryStill from './StoryStill.vue'
import {storyCel} from '../storyArt'

const props=defineProps<{session:StorySession; record:RecordItem}>()
const emit=defineEmits<{saved:[s:StorySession]}>()
const choosing=ref(false), grading=ref(false), error=ref(''), titleEl=ref<HTMLElement>()
const {waiting,expired,deadline,waitUntil}=useModelWait()
const cel=computed(()=>storyCel(props.session.version,props.session.screen.id))
const judging=computed(()=>props.session.closed && !props.session.report && !expired.value &&
  (waiting.value || props.session.score_status==='scoring'))
const waitKey=`scamsense.score-wait.${props.record.id}`
function rememberWait(until:number){
  waitUntil(until)
  try{if(until)sessionStorage.setItem(waitKey,String(until));else sessionStorage.removeItem(waitKey)}catch{ /* In-memory timer remains available. */ }
}
try{const stored=Number(sessionStorage.getItem(waitKey));if(stored>0)waitUntil(stored)}catch{ /* No tab storage. */ }
let gradeAttempt=0
let pending: {revision:number; option:string; id:string}|undefined
const changes=(s:StoryStep)=>(Object.keys(s.after) as (keyof typeof stateLabels)[]).filter(k=>s.before[k]!==s.after[k]).map(k=>stateLabels[k])
const material=computed(()=>props.session.state.submitted?'已提交模拟项目 A':'未提交模拟项目')
const notebook=computed(()=>{
  const seen=[...props.session.history.map(s=>s.seen),props.session.screen]
  return keys.map(role=>({role,notes:[...new Set(seen.flatMap(s=>s.lines.filter(l=>l.role===role&&l.clue).map(l=>l.clue!)))]})).filter(g=>g.notes.length)
})
async function refresh(){const s=await getSession(props.record);if(s.mode==='story')emit('saved',s);return s}
async function choose(option:string){
  if(choosing.value||props.session.closed)return
  const at=props.session
  choosing.value=true;error.value=''
  try{
    if(pending?.revision!==at.revision||pending.option!==option)pending={revision:at.revision,option,id:crypto.randomUUID()}
    const s=await chooseOption(props.record,at,option,pending.id);emit('saved',s);pending=undefined
  }catch(e){
    error.value=(e as Error).message
    try{const s=await refresh();if(s.mode==='story'&&s.history[at.revision]?.picked.id===option){error.value='';pending=undefined}}catch{ /* Keep the same request for a retry. */ }
  }finally{choosing.value=false}
}
async function grade(){
  if(waiting.value||props.session.report)return
  const attempt=++gradeAttempt
  rememberWait(Date.now()+MODEL_WAIT_MS)
  grading.value=true;error.value=''
  try{
    const previousRetry=props.session.score_retry_at
    const s=await scoreStory(props.record)
    if(attempt!==gradeAttempt)return
    if (s.report || (s.score_status === 'failed' && !s.score_retry_at)) rememberWait(0)
    else if (s.score_retry_at && s.score_retry_at === previousRetry) rememberWait(s.score_retry_at * 1000)
    emit('saved',s)
  }
  catch(e){
    if(attempt!==gradeAttempt)return
    if(!(e instanceof ModelResultPending)){rememberWait(0);error.value=(e as Error).message}
    try {
      const s = await getSession(props.record)
      if (attempt === gradeAttempt && s.mode === 'story') emit('saved', s)
    } catch { /* Polling can recover an already saved report. */ }
  }finally{if(attempt===gradeAttempt)grading.value=false}
}
watch([() => props.session.score_status, () => props.session.score_retry_at], ([status,retryAt],_,cleanup)=>{
  if(status==='ready'||(status==='failed'&&!retryAt)){rememberWait(0);return}
  if(retryAt && !deadline.value)rememberWait(retryAt*1000)
  if(status!=='pending'||deadline.value)return
  // Background tabs can suspend animation frames even after the ending is mounted.
  const timer=window.setTimeout(grade,0);cleanup(()=>window.clearTimeout(timer))
},{immediate:true,flush:'post'})
useModelRecovery(
  () => !grading.value && (props.session.score_status === 'scoring' || (waiting.value && props.session.score_status === 'pending')),
  () => getSession(props.record),
  s => { if (s.mode === 'story') emit('saved', s) },
)
watch(()=>props.session.revision,async()=>{await nextTick();titleEl.value?.focus({preventScroll:true});window.scrollTo(0,0)})
function showStep(id:number){const el=document.getElementById(`step-${id}`) as HTMLDetailsElement|null;if(el){el.open=true;el.scrollIntoView({block:'center'});el.querySelector('summary')?.focus({preventScroll:true})}}
</script>
<template>
  <header class="page-intro compact"><div class="eyebrow"><span></span> CASE FILE / 01 <i>·</i> 校园求职</div><div class="title-line"><h1>{{session.title}}</h1><span class="stage-pill">{{session.closed?'已归档':'剧情进行中'}}</span></div><p>{{session.closed?'结局与每一步选择均已保存，可在训练记录回看。':'根据当时看到的信息作选择。离开后可以从本场继续。'}}</p></header>
  <div v-if="error" class="field-error" role="alert">{{error}}</div>
  <div class="story-grid"><div class="story-main">
    <section :key="session.screen.id" :class="['scene-sheet',{outcome:session.closed}]" aria-labelledby="scene-title">
      <header class="scene-meta"><span class="window-label"><i aria-hidden="true"></i>{{session.closed?'CASE OUTCOME / 剧情结局':`SCENE / ${String(session.revision+1).padStart(2,'0')}`}}</span><span><MapPin :size="13" aria-hidden="true"/>{{session.screen.place}}</span></header>
      <StoryStill v-if="cel && !session.closed" :cel="cel"/>
      <div class="scene-body"><h2 id="scene-title" ref="titleEl" tabindex="-1">{{session.screen.title}}</h2><p class="scene-intro">{{session.screen.intro}}</p>
        <div v-if="session.closed" class="ending-art">
          <GradingWhale v-if="judging" :steps="session.history.length"><StoryStill v-if="cel" :cel="cel"/></GradingWhale>
          <StoryStill v-else-if="cel" :cel="cel"/>
        </div>
        <div v-for="(line,i) in session.screen.lines" :key="i" :class="['story-line','voice-'+line.role]">
          <Portrait v-if="line.role!=='notice'&&line.role!=='record'" :role="line.role"/><span v-else class="doc-icon"><FileText :size="24" aria-hidden="true"/></span>
          <div><div class="speaker"><b>{{speakerNames[line.role]}}</b><small v-if="line.role!=='notice'&&line.role!=='record'">{{roles[line.role].job}}</small></div><p>{{line.text}}</p></div>
        </div>
      </div>
    </section>
    <section v-if="!session.closed" class="action-sheet" aria-labelledby="action-question" :aria-busy="choosing">
      <div class="eyebrow"><span></span>{{session.screen.kind==='judgment'?'YOUR JUDGMENT / 判断依据':'YOUR MOVE / 选择行动'}}</div><h3 id="action-question">{{session.screen.question}}</h3>
      <button v-for="(o,i) in session.screen.options" :key="session.screen.id+o.id" class="action-option" :data-option="o.id" :disabled="choosing" @click="choose(o.id)"><span class="option-key" aria-hidden="true">{{String.fromCharCode(65+i)}}</span><span>{{o.label}}</span><ChevronRight :size="16" aria-hidden="true"/></button>
    </section>
    <section v-else-if="!judging" class="grade-sheet panel" aria-label="本局评分" aria-live="polite"><div class="eyebrow"><span></span> FIELD ASSESSMENT / 本局评分</div>
      <template v-if="session.report"><div class="score-top"><div class="report-author"><img src="/story-art/deepseek-reader-avatar.webp" width="52" height="52" alt="DeepSeek 大肥鱼"><h2>你的判断报告</h2></div><strong>{{session.report.total}}<small> / 100</small></strong></div>
        <article v-for="d in session.report.dimensions" :key="d.key" class="score-row"><div class="score-label"><h3>{{d.label}}</h3><b>{{d.score}} / {{d.max}}</b></div><div class="score-meter" aria-hidden="true"><i :style="{width:100*d.score/d.max+'%'}"></i></div><p>{{d.reason}}</p>
          <button v-for="c in d.citations" :key="c.id" class="citation" @click="showStep(c.id)"><CornerDownLeft :size="14" aria-hidden="true"/>第 {{c.seq}} 步 · {{c.label}}</button>
        </article><div class="suggestion"><b>下次可以这样做</b><p>{{session.report.suggestion}}</p></div>
      </template>
      <template v-else><h2>{{expired||session.score_status==='failed'?'评分未完成':'结局已保存'}}</h2>
        <p>{{expired?'等了两分钟，还没有收到完整报告。你的结局和选择都已保存。':session.score_error||'模型会根据你点过的行动和判断生成报告。'}}</p>
        <button v-if="!waiting && (expired || session.score_status==='failed')" class="btn primary small" @click="grade"><RefreshCw :size="14" aria-hidden="true"/>重试评分</button>
      </template>
    </section>
  </div>
  <aside class="fieldbook panel" aria-labelledby="book-title"><div class="book-head"><div class="eyebrow"><ClipboardList :size="14" aria-hidden="true"/> FIELD BOOK</div><h2 id="book-title">本局手记</h2></div>
    <div class="book-body"><div v-if="session.state.paid" class="material"><small>模拟账本</small><b>已支付 {{session.state.paid_again?496:198}} 元</b><p>{{session.state.reported?'已登记处理，退款待确认。':'尚无退款入账。'}}</p></div><div class="material"><small>顾问意向卡</small><b>{{material}}</b><p v-if="session.state.forwarded">已进入推荐名单</p><p v-else-if="session.state.stopped">已停止后续推荐</p><p v-if="session.state.original">已保留带春季页脚的原图</p></div>
      <h3>角色透露的线索</h3><p class="hint">记在说话人名下，不算作你的判断。</p><div v-for="g in notebook" :key="g.role" class="clue-group"><b>{{roles[g.role].name}}</b><ul><li v-for="note in g.notes" :key="note">{{note}}</li></ul></div><p v-if="!notebook.length" class="hint">还没有角色透露线索。</p>
    </div>
  </aside></div>
  <section v-if="session.history.length" class="trail-section" aria-label="选择轨迹"><header class="section-head"><div><div class="eyebrow">DECISION LOG / 已保存 {{session.history.length}} 步</div><h2>你的选择轨迹</h2></div></header>
    <details v-for="s in session.history" :key="s.id" :id="`step-${s.id}`" class="trail panel"><summary><span>{{String(s.seq).padStart(2,'0')}}</span><div><small>{{s.seen.title}} · {{s.picked.kind==='judgment'?'我的判断':'我的行动'}}</small><b>{{s.picked.label}}</b></div><ChevronRight :size="16" aria-hidden="true"/></summary>
      <div class="trail-body"><b>当时可见 · {{s.seen.place}}</b><p>{{s.seen.intro}}</p><p v-for="(l,i) in s.seen.lines" :key="i"><b>{{speakerNames[l.role]}}：</b>{{l.text}}</p><p><b>{{s.seen.question}}</b></p><ul><li v-for="o in s.seen.options" :key="o.id">{{o.label}} <strong v-if="o.id===s.picked.id">← 你选了这一项</strong></li></ul><p>本步状态变化：{{changes(s).join('、')||'没有变更资料或留存状态'}}。</p></div>
    </details>
  </section>
  <details class="guide-item"><summary><span>评分量规 · 四个维度的高、中、低分依据</span><BookOpenText :size="16" aria-hidden="true"/></summary><div v-for="r in session.rubric" :key="r.key" class="rule"><b>{{r.label}} · {{r.max}} 分</b><p>高分 {{r.high}}</p><p>中分 {{r.mid}}</p><p>低分 {{r.low}}</p></div></details>
  <div class="report-end"><a href="#/archive" class="btn light"><FolderClock :size="15" aria-hidden="true"/>训练记录</a><a v-if="session.closed" href="#/desk" class="btn primary">回到工作台 <ArrowRight :size="15" aria-hidden="true"/></a></div>
</template>
<style scoped>
.story-grid{display:grid;grid-template-columns:minmax(0,2.15fr) minmax(235px,.85fr);gap:22px;align-items:start}.story-main{min-width:0}.scene-sheet{background:var(--panel);border:2px solid var(--dark);border-radius:var(--corner);box-shadow:3px 3px 0 var(--shadow)}.scene-meta,.scene-meta>span,.speaker,.score-top,.score-label,.trail summary{display:flex;align-items:center}.scene-meta{flex-wrap:wrap;justify-content:space-between;gap:7px 15px;padding:9px 17px;color:#ece6ed;background:var(--dark);font-size:12px}.scene-meta>span{gap:6px}.window-label{color:#bde5d4;font:600 11px/1.5 var(--mono);letter-spacing:1.4px}.window-label i{width:6px;height:6px;background:currentColor;margin-right:3px}.scene-body,.grade-sheet{padding:clamp(16px,2.2vw,27px)}.scene-sheet h2,.grade-sheet h2,.fieldbook h2{font:400 30px/1.27 var(--display)}.scene-sheet h2:focus:not(:focus-visible){outline:none}.scene-intro,.story-line p,.grade-sheet p,.trail-body{font-size:15px;line-height:1.85;overflow-wrap:anywhere}.scene-intro{margin-top:9px}.story-line{display:flex;align-items:flex-start;gap:13px;margin-top:15px;border:1px solid #bccbc1;border-left:4px solid #639382;background:#edf3e9;padding:13px}.story-line.voice-chen{border-color:#d6b9a3;border-left-color:#ac7859;background:#faf0e4}.story-line.voice-lin{border-color:#c8bad2;border-left-color:#9280a5;background:#f2edf6}.story-line.voice-record,.story-line.voice-notice{border-color:#c8bdac;border-left-color:#978879;background:#f2eee4}.story-line .portrait,.doc-icon{width:46px;height:46px;flex:none}.doc-icon{display:grid;place-items:center;background:#e6dfcf;border:1px solid #a99d8c;color:#65594f}.speaker{gap:9px;flex-wrap:wrap}.speaker b{font-size:15px}.speaker small{font-size:11px;color:var(--muted)}.story-line p{margin-top:3px}.outcome .scene-meta{background:var(--gold);color:#47394a;border-bottom:1px solid var(--dark)}.outcome .window-label{color:#614833}.outcome .scene-body{background:#fff8e8}.action-sheet{margin:23px 0 17px}.action-sheet h3{font-size:18px;line-height:1.6;margin:6px 0 12px}.action-option{width:100%;display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:12px;text-align:left;min-height:49px;margin:8px 0;background:var(--panel);border:1px solid #9f939f;box-shadow:2px 2px 0 #d5cabe;padding:9px 13px;font-size:15px;line-height:1.7}.option-key,.trail summary>span{display:grid;place-items:center;min-width:27px;height:27px;background:#eae4ed;border:1px solid #a69aaf;font:400 18px/1 var(--display)}.action-option>svg{color:#6c6471}.action-option:hover:not(:disabled),.action-option:focus-visible{background:#ebf4e9;border-color:#527e76;box-shadow:2px 2px 0 #799d8f}.action-option:hover:not(:disabled) .option-key,.action-option:focus-visible .option-key{background:var(--mint);border-color:#699487}.action-option:not(:disabled):active{transform:translate(1px,1px);box-shadow:none}
.fieldbook{background:#f8efdb;border:1px solid #a99981;box-shadow:3px 3px #d8cfbf;min-width:0}.book-head{background:#ebe0c4;padding:17px 17px 12px;border-bottom:1px dashed #b7a78e;position:relative}.book-head::after{content:'';position:absolute;top:11px;right:13px;width:26px;height:4px;background:repeating-linear-gradient(90deg,#9a8b76 0 4px,transparent 4px 8px)}.fieldbook h2{font-size:24px;margin-top:4px}.book-body{padding:16px 17px 18px}.material{padding:11px 13px;background:#fffcf1;border:1px solid #bbae96;box-shadow:2px 2px #e2d4ba;margin-bottom:17px}.material small,.hint,.clue-group li,.rule p{font-size:13px;color:var(--muted);line-height:1.75}.material b,.clue-group b{display:block;font-size:14px;margin-top:3px}.material p{font-size:13px;line-height:1.7;color:#514a50}.fieldbook h3,.rule b,.suggestion b{font-size:15px}.hint{margin-top:3px}.clue-group{border-top:1px dashed #c7bba3;padding-top:9px;margin-top:9px}.clue-group ul{padding-left:17px;margin:3px 0 0;list-style-type:square}.grade-sheet{margin:21px 0 13px}.grade-sheet h2{font-size:24px;margin:8px 0}.score-top{gap:12px;justify-content:space-between}.score-top strong{font:400 36px/1.4 var(--display);color:#315c52;white-space:nowrap}.score-top small{font:13px var(--mono)}.score-row,.rule{border-top:1px dashed var(--line);padding:13px 0}.score-label{gap:12px;justify-content:space-between}.score-row h3{font-size:16px}.score-label b{font:600 13px var(--mono)}.score-meter{height:5px;background:#e7e0d4;margin:8px 0}.score-meter i{display:block;height:100%;background:#689889}.citation{display:flex;align-items:baseline;gap:6px;border:0;background:transparent;padding:7px 1px;text-align:left;font-size:13px;line-height:1.6;color:#2a605b;text-decoration:underline;text-underline-offset:3px}.citation svg{align-self:flex-start;margin-top:3px;flex:none}.grade-sheet .btn{margin-top:13px}.suggestion{background:#e7f0e4;border-left:4px solid #719788;padding:12px 15px}.trail-section{margin:22px 0}.trail{margin:8px 0;scroll-margin:16px}.trail summary{list-style:none;gap:12px;padding:12px 16px}.trail summary::-webkit-details-marker{display:none}.trail summary>span{min-width:30px;height:30px;font-size:16px}.trail summary small,.trail summary b{display:block}.trail summary small{color:var(--muted);font-size:12px}.trail summary b{font-size:14px;margin-top:3px}.trail summary>svg{margin-left:auto;flex:none}.trail[open]{border-color:#7f7189}.trail[open] summary{background:#eee8f0}.trail[open] summary>svg{transform:rotate(90deg)}.trail-body{padding:15px 18px;border-top:1px solid var(--line);font-size:14px}.trail-body p{margin-top:6px}.trail-body ul{padding-left:20px}.trail-body strong{color:#2f5f55}.rule{margin-top:8px}.rule p{margin:4px 0 0}.rule:last-child{padding-bottom:0}
@media(max-width:780px){.story-grid{grid-template-columns:1fr;gap:14px}.book-body{padding:14px}.scene-meta{padding:8px 12px}.scene-sheet h2{font-size:24px}.action-sheet{margin-bottom:0}.fieldbook{margin-bottom:9px}}
@media(max-width:480px){.scene-body,.grade-sheet{padding:14px}.story-line{gap:9px;padding:10px;border-left-width:3px}.story-line .portrait,.doc-icon{width:36px;height:36px}.scene-meta{gap:4px 8px}.scene-meta>span{font-size:11px}.action-sheet{margin-top:19px}.action-sheet h3{font-size:16px}.action-option{gap:8px;padding:10px;font-size:14px}.compact .title-line h1{font-size:24px}.trail summary{padding:10px}.trail-body{padding:12px}.score-top strong{font-size:30px}.grade-sheet h2{font-size:24px}}
.ending-art{margin:13px 0 15px}.report-author{display:flex;align-items:center;gap:10px}.report-author img{border-radius:50%;border:1px solid #a58e9b;width:clamp(38px,5vw,52px);height:auto}
</style>
