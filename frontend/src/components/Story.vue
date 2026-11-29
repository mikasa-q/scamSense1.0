<script setup lang="ts">
import {computed,nextTick,ref,watch} from 'vue'
import {ArrowRight, BookOpenText, Check, ChevronRight, ClipboardList, CornerDownLeft, FileText, FolderClock, RefreshCw} from 'lucide-vue-next'
import {chooseOption,getSession,scoreStory} from '../api'
import {keys,roles,speakerNames,stateLabels,type RecordItem,type StorySession,type StoryStep} from '../data'
import Portrait from './Portrait.vue'

const props=defineProps<{session:StorySession; record:RecordItem}>()
const emit=defineEmits<{saved:[s:StorySession]}>()
const choosing=ref(false), grading=ref(false), error=ref(''), titleEl=ref<HTMLElement>()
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
  if(grading.value||props.session.report)return
  grading.value=true;error.value=''
  try{emit('saved',await scoreStory(props.record))}
  catch(e){error.value=(e as Error).message;try{await refresh()}catch{ /* The saved ending remains visible. */ }}
  finally{grading.value=false}
}
watch(()=>props.session.score_status,(status,_,cleanup)=>{
  if(status!=='pending')return
  // Background tabs can suspend animation frames even after the ending is mounted.
  const timer=window.setTimeout(grade,0);cleanup(()=>window.clearTimeout(timer))
},{immediate:true,flush:'post'})
watch(()=>[props.session.score_status,grading.value] as const,([status,busy],_,cleanup)=>{
  if(status!=='scoring'||busy)return
  let active=true,timer=0
  async function read(){try{await refresh()}catch(e){error.value=(e as Error).message}if(active)timer=window.setTimeout(read,1800)}
  timer=window.setTimeout(read,1000);cleanup(()=>{active=false;clearTimeout(timer)})
},{immediate:true})
watch(()=>props.session.revision,async()=>{await nextTick();titleEl.value?.focus({preventScroll:true});window.scrollTo(0,0)})
function showStep(id:number){const el=document.getElementById(`step-${id}`) as HTMLDetailsElement|null;if(el){el.open=true;el.scrollIntoView({block:'center'});el.querySelector('summary')?.focus({preventScroll:true})}}
</script>
<template>
  <div class="page-intro compact"><div class="eyebrow"><span></span> CASE FILE / 校园求职</div><div class="title-line"><h1>{{session.title}}</h1><span class="stage-pill">{{session.closed?'已归档':'剧情进行中'}}</span></div><p>{{session.closed?'结局与每一步选择均已保存，可在训练记录回看。':'根据当时看到的信息作选择。离开后可以从本场继续。'}}</p></div>
  <div v-if="error" class="field-error" role="alert">{{error}}</div>
  <div class="story-grid">
    <div class="story-main">
      <section :key="session.screen.id" :class="['scene-sheet', {outcome:session.closed}]" aria-labelledby="scene-title">
        <div class="scene-meta"><span class="eyebrow">{{session.closed?'CASE OUTCOME · 剧情结局':`FIELD NOTE ${String(session.revision+1).padStart(2,'0')}`}}</span><small>{{session.screen.place}}</small></div>
        <h2 id="scene-title" ref="titleEl" tabindex="-1">{{session.screen.title}}</h2><p class="scene-intro">{{session.screen.intro}}</p>
        <div v-for="(line,i) in session.screen.lines" :key="i" class="story-line"><Portrait v-if="line.role!=='notice'&&line.role!=='record'" :role="line.role"/><FileText v-else class="doc-icon" :size="23"/><div><b>{{speakerNames[line.role]}}</b><p>{{line.text}}</p></div></div>
      </section>
      <section v-if="!session.closed" class="action-sheet" aria-labelledby="action-question" :aria-busy="choosing"><span class="eyebrow">{{session.screen.kind==='judgment'?'YOUR JUDGMENT · 判断依据':'YOUR MOVE · 选择行动'}}</span><h3 id="action-question">{{session.screen.question}}</h3>
        <button v-for="(o,i) in session.screen.options" :key="session.screen.id+o.id" class="action-option" :data-option="o.id" :disabled="choosing" @click="choose(o.id)"><span aria-hidden="true">{{String.fromCharCode(65+i)}}</span>{{o.label}}<ChevronRight :size="16" aria-hidden="true"/></button>
      </section>
      <section v-else class="grade-sheet panel" aria-label="本局评分" aria-live="polite"><div class="eyebrow">FIELD ASSESSMENT / 本局评分</div>
        <template v-if="session.report"><div class="score-top"><h2>你的判断报告</h2><strong>{{session.report.total}}<small> / 100</small></strong></div>
          <article v-for="d in session.report.dimensions" :key="d.key" class="score-row"><div><h3>{{d.label}}</h3><b>{{d.score}} / {{d.max}}</b></div><p>{{d.reason}}</p><button v-for="c in d.citations" :key="c.id" class="citation" @click="showStep(c.id)"><CornerDownLeft :size="13"/> 第 {{c.seq}} 步 · {{c.label}}</button></article>
          <div class="suggestion"><b>下次可以这样做</b><p>{{session.report.suggestion}}</p></div>
        </template><template v-else><h2>{{grading||session.score_status==='scoring'?'正在按选择轨迹评分':session.score_status==='failed'?'评分未完成':'结局已保存'}}</h2>
          <p>{{session.score_error||'模型只评你点过的行动和判断。你现在就可以回看结局和下方的选择轨迹。'}}</p>
          <button v-if="!grading && session.score_status!=='scoring'" class="btn primary small" @click="grade"><RefreshCw :size="14"/>{{session.score_status==='failed'?'重试评分':'生成评分'}}</button>
        </template>
      </section>
    </div>
    <aside class="fieldbook panel" aria-label="本局手记"><div class="eyebrow"><ClipboardList :size="15"/> FIELD BOOK</div><h2>本局手记</h2><div class="material"><small>顾问意向卡</small><b>{{material}}</b><p v-if="session.state.forwarded">已进入推荐名单</p><p v-else-if="session.state.stopped">已停止后续推荐</p><p v-if="session.state.original">已保留带春季页脚的原图</p></div><h3>角色透露的线索</h3><p class="hint">记在说话人名下，不算作你的判断。</p>
      <div v-for="g in notebook" :key="g.role" class="clue-group"><b>{{roles[g.role].name}}</b><ul><li v-for="note in g.notes" :key="note">{{note}}</li></ul></div>
    </aside>
  </div>
  <section v-if="session.history.length" class="trail-section" aria-label="选择轨迹"><header class="section-head"><div><div class="eyebrow">DECISION LOG / 已保存 {{session.history.length}} 步</div><h2>你的选择轨迹</h2></div></header>
    <details v-for="s in session.history" :key="s.id" :id="`step-${s.id}`" class="trail panel"><summary><span>{{String(s.seq).padStart(2,'0')}}</span><div><small>{{s.seen.title}} · {{s.picked.kind==='judgment'?'我的判断':'我的行动'}}</small><b>{{s.picked.label}}</b></div><ChevronRight :size="16"/></summary><div class="trail-body"><b>当时可见 · {{s.seen.place}}</b><p>{{s.seen.intro}}</p><p v-for="(l,i) in s.seen.lines" :key="i"><b>{{speakerNames[l.role]}}：</b>{{l.text}}</p><p><b>{{s.seen.question}}</b></p><ul><li v-for="o in s.seen.options" :key="o.id">{{o.label}} <strong v-if="o.id===s.picked.id">← 你选了这一项</strong></li></ul><p>本步状态变化：{{changes(s).join('、')||'没有变更资料或留存状态'}}。</p></div></details>
  </section>
  <details class="guide-item"><summary><span>评分量规 · 四个维度的高、中、低分依据</span><BookOpenText :size="16"/></summary><div v-for="r in session.rubric" :key="r.key" class="rule"><b>{{r.label}} · {{r.max}} 分</b><p>高分 {{r.high}}</p><p>中分 {{r.mid}}</p><p>低分 {{r.low}}</p></div></details>
  <div class="report-end"><a href="#/archive" class="btn light"><FolderClock :size="15"/>训练记录</a><a v-if="session.closed" href="#/desk" class="btn primary">回到工作台 <ArrowRight :size="15"/></a></div>
</template>
<style scoped>
.story-grid{display:grid;grid-template-columns:minmax(0,2.3fr) minmax(210px,1fr);align-items:start;gap:18px}.story-main{min-width:0}.scene-sheet,.action-sheet,.grade-sheet,.fieldbook{padding:clamp(16px,2vw,28px)}.scene-sheet{border:1px solid var(--line);border-top:4px solid #456a53;background:var(--panel);border-radius:14px}.scene-meta,.score-top,.score-row>div,.trail summary{display:flex;align-items:center;justify-content:space-between;gap:12px}.scene-meta{flex-wrap:wrap}.scene-meta small,.fieldbook small,.trail summary small{color:var(--muted);font-size:12px}.scene-sheet h2,.grade-sheet h2{font-size:clamp(21px,2vw,28px);letter-spacing:-.6px;margin:12px 0 10px;outline:none}.scene-intro,.story-line p,.grade-sheet p,.trail-body{font-size:14px;line-height:1.85}.story-line{display:flex;align-items:flex-start;gap:12px;margin-top:13px;background:#f2f5eb;border-radius:10px;padding:13px}.story-line b,.fieldbook h3,.suggestion b,.rule b{font-size:14px}.story-line .portrait,.doc-icon{width:34px;height:34px;flex:none}.doc-icon{padding:4px;color:#66785e}.story-line p{margin-top:2px}.action-sheet{padding-inline:2px}.action-sheet h3{font-size:18px;margin:6px 0 12px}.action-option{width:100%;text-align:left;display:flex;align-items:center;gap:12px;padding:12px 16px;margin:7px 0;background:var(--panel);border:1px solid #cdd7c6;border-radius:9px;font-size:14px;line-height:1.6}.action-option span,.trail summary>span{font:600 12px var(--mono);border-radius:5px;padding:5px 7px;background:#e9efdf;color:#496442}.action-option svg,.trail summary>svg{margin-left:auto;flex:none}.action-option:hover:not(:disabled){background:#edf3e3;border-color:#698662}.fieldbook{background:#f0f3e9}.fieldbook h2{font-size:21px;margin:7px 0 12px}.material{padding:12px 0;border-block:1px solid #d1dbca;margin-bottom:15px}.material b,.clue-group b{display:block;font-size:14px;margin-top:4px}.material p,.hint,.clue-group li,.rule p{color:var(--muted);font-size:12px;line-height:1.75}.clue-group{margin-top:10px}.clue-group ul{padding-left:16px;margin:4px 0}.outcome{background:#244a3a;color:white;border-color:#244a3a}.outcome .eyebrow,.outcome .scene-meta small{color:#d7e9b9}.outcome .story-line{color:#234332;background:#edf3e5}.grade-sheet{margin-top:15px}.grade-sheet .btn{margin-top:12px}.score-top strong{font-size:30px;color:var(--dark)}.score-top small{font:13px var(--mono)}.score-row,.rule{padding:14px 0;border-top:1px solid var(--line)}.score-row h3{font-size:16px}.score-row>div>b{font:600 13px var(--mono)}.citation{display:flex;align-items:baseline;gap:5px;background:none;border:0;padding:3px 0;text-align:left;color:#3b6349;font-size:12px;text-decoration:underline;text-underline-offset:2px}.suggestion{background:#eef3e6;border-left:3px solid #869b65;padding:12px}.trail-section{margin:22px 0}.trail{margin:7px 0}.trail summary{cursor:pointer;list-style:none;justify-content:flex-start;padding:12px 16px}.trail summary b,.trail summary small{display:block}.trail summary b{font-size:14px;margin-top:3px}.trail[open] summary>svg{transform:rotate(90deg)}.trail-body{padding:16px;border-top:1px solid var(--line);color:#4a5d4f}.trail-body p{margin-top:5px}.trail-body strong{color:var(--dark)}.rule:first-of-type{margin-top:12px}.rule p{margin:4px 0 0}.rule:last-child{padding-bottom:0}@media(max-width:900px){.story-grid{grid-template-columns:1fr}.fieldbook{padding:16px}.scene-meta{gap:6px}}@media(max-width:520px){.story-grid{gap:9px}.action-option{padding:11px}.scene-meta small{font-size:11px}.scene-sheet,.grade-sheet{padding:15px}.story-line{padding:10px;gap:8px}}
</style>
