<script setup lang="ts">
import {computed,nextTick,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {ArrowLeft, ArrowRight, BookOpenText, ChevronRight, FolderClock, Gamepad2, Menu, NotebookPen, Plus, RefreshCw, ShieldCheck, X} from 'lucide-vue-next'
import Desk from './components/Desk.vue'
import DialogueDesk from './components/DialogueDesk.vue'
import Chat from './components/Chat.vue'
import Story from './components/Story.vue'
import Review from './components/Review.vue'
import {captureInvitation,createSession,getSession,health} from './api'
import {dateText,keys,scene,stages,type RecordItem,type Role,type Session,type StorySession} from './data'
const titles={desk:'训练工作台',archive:'训练记录',sample:'示例复盘',guide:'训练指南',story:'多结局剧情',chat:'角色私聊',review:'训练复盘'} as const
type Page=keyof typeof titles
function route() {
  const [path,query]=location.hash.slice(1).split('?');const [p,id,role]=(path||'/desk').split('/').filter(Boolean)
  return {page:(p && Object.hasOwn(titles,p)?p:'desk') as Page,id:id||'',role:keys.includes(role as Role)?role as Role:'wang' as Role,target:Number(new URLSearchParams(query).get('m')||0)}
}
const invited=ref(captureInvitation()), classroom=ref(false)
const r=ref(route()), menu=ref(false), error=ref(''),loading=ref(false),starting=ref(false), config=ref<boolean|null>(null), session=ref<Session|StorySession|null>(null)
const storage='scamsense.archive.v1'
function savedRecords():RecordItem[] {try {const value=JSON.parse(localStorage.getItem(storage)||'[]');return Array.isArray(value)?value.filter(x=>typeof x.id==='string'&&typeof x.token==='string'&&typeof x.created==='string'):[]}catch{return []}}
const records=ref(savedRecords())
const latestDialogue=computed(()=>records.value.find(item=>item.mode!=='story'&&!item.closed))
const latestStory=computed(()=>records.value.find(item=>item.mode==='story'&&!item.closed))
const storyDesk=computed(()=>r.value.page==='story'&&!r.value.id)
const current=computed(()=>records.value.find(v=>v.id===r.value.id))
watch(records,v=>{try{localStorage.setItem(storage,JSON.stringify(v))}catch{error.value='浏览器未允许保存凭据。离开此页面后可能无法恢复本场训练。'}},{deep:true,flush:'sync'})
function accept(s:Session|StorySession) {
  const item=records.value.find(v=>v.id===s.id)
  if(item)Object.assign(item,s.mode==='story'?{mode:'story',closed:s.closed,count:s.revision,title:s.title,lastScene:s.screen.title}:{closed:s.closed,stage:s.stage,count:s.messages.length})
  if(r.value.id===s.id)session.value=s
}
function recordUrl(item:RecordItem){return item.mode==='story'?`#/story/${item.id}`:item.closed?`#/review/${item.id}`:`#/chat/${item.id}/wang`}
let loadSeq=0
async function load(quiet=false) {const id=r.value.id,seq=++loadSeq;if(!quiet)error.value='';if(storyDesk.value||!['story','chat','review'].includes(r.value.page)){session.value=null;loading.value=false;return}
  if(!current.value){session.value=null;loading.value=false;error.value='当前浏览器没有这场训练的访问凭据。请返回工作台开始新训练。';return}
  if(session.value?.id!==id)session.value=null;if(!quiet)loading.value=!session.value
  try {const s=await getSession(current.value);if(seq===loadSeq&&r.value.id===id){accept(s);if(s.mode==='story'&&r.value.page!=='story')location.replace(`#/story/${id}`);else if(s.mode!=='story'&&(r.value.page==='story'||(r.value.page==='review'&&!s.review)))location.replace(`#/chat/${id}/wang`)}}
  catch(e) {if(seq===loadSeq)error.value=(e as Error).message}finally{if(seq===loadSeq)loading.value=false}}
async function check(){try{const h=await health();config.value=h.model_configured;classroom.value=h.invite_required}catch{config.value=null}}
async function start(mode:'dialogue'|'story'='dialogue', role:Role='wang', force=false) {
  if(starting.value)return
  starting.value=true
  error.value=''
  try {
    let item=mode==='story'?latestStory.value:latestDialogue.value
    if(force||!item){
      const created=await createSession(mode)
      item={...created,closed:false,count:0,stage:0}
      records.value.unshift(item)
    }
    location.hash=mode==='story'?recordUrl(item):`#/chat/${item.id}/${role}`
  }catch(e){error.value=(e as Error).message}finally{starting.value=false}
}
function locationToReview(){location.hash=`#/review/${r.value.id}`}
function routeChange(){invited.value=captureInvitation();const old=r.value;r.value=route();menu.value=false;error.value='';document.title=`${titles[r.value.page]} · ScamSense`;if(r.value.page!==old.page || r.value.id!==old.id){window.scrollTo(0,0);load()}if(r.value.page==='chat')check()}
function stored(e:StorageEvent){if(e.key===storage){records.value=savedRecords();if(!current.value&&['story','chat','review'].includes(r.value.page))load()}}
function documentFocus(){document.getElementById('main-content')?.focus()}
function closeNavigation(){if(menu.value){menu.value=false;nextTick(()=>document.getElementById('main-content')?.focus({preventScroll:true}))}}
function esc(e:KeyboardEvent){if(e.key==='Escape'&&menu.value){menu.value=false;document.getElementById('nav-toggle')?.focus()}}
const sampleHeight=ref(730);let observer:ResizeObserver|undefined
function fitSample(e:Event) {observer?.disconnect();const el=(e.target as HTMLIFrameElement).contentDocument?.body;if(!el)return;const fit=()=>{sampleHeight.value=Math.ceil(el.getBoundingClientRect().height)+4};observer=new ResizeObserver(fit);observer.observe(el);fit()}
onMounted(()=>{window.addEventListener('hashchange',routeChange);window.addEventListener('storage',stored);window.addEventListener('keydown',esc);document.title=`${titles[r.value.page]} · ScamSense`;load();check()})
onBeforeUnmount(()=>{window.removeEventListener('hashchange',routeChange);window.removeEventListener('storage',stored);window.removeEventListener('keydown',esc);observer?.disconnect()})
const nav=[{page:'desk',label:'训练工作台',icon:BookOpenText},{page:'story',label:'多结局剧情版',icon:Gamepad2},{page:'archive',label:'训练记录',icon:FolderClock},{page:'sample',label:'示例复盘',icon:NotebookPen},{page:'guide',label:'训练指南',icon:BookOpenText}]
const navPage=computed(()=>r.value.page==='chat'?'desk':r.value.page==='review'?'archive':r.value.page)
const guides=[
  {q:'怎样开始自由对话？',a:'工作台可以直接选择陈浩、林悦或王宇。只输入虚构资料。复盘会列出你亲自提出的问题和判断，并附上原话。'},
  {q:'怎么玩这个案件？',a:'从班群里的一张招聘截图开始，每幕选择一个行动。有时你选择见谁，有时是判断哪条信息更可信。不需要输入文字或真实资料。'},
  {q:'资料真的提交了吗？',a:'只有明确选择提交，模拟项目 A 才进入顾问的虚构初筛表。暂缓、听介绍或退出都不等于提交；后来叫停也不等于删除已收的副本。'},
  {q:'角色告诉我的事也算分吗？',a:'不算。手记按说话人归档线索，评分引用只能来自你亲自选过的行动或判断。点击报告里的引用可以查看当时的场景。'},
  {q:'为什么同一结局可以不同分？',a:'模型根据完整路径，分别评风险识别（25）、主动核实（30）、决策合理性（25）和证据分析（20）。量规在剧情页可以展开。模型失败不影响结局，重试不必重玩。'},
  {q:'怎么续玩或查旧记录？',a:'在同一浏览器、同一网址打开训练记录，可以继续未结束的私聊或剧情，也可以回看已完成的记录。浏览器保存访问凭据，清除后不能只凭链接找回。'}]
</script>
<template><a class="skip-link" href="#main-content" @click.prevent="documentFocus">跳至主要内容</a><div class="app-shell">
  <header class="masthead"><div class="mast-inner">
    <a href="#/desk" class="brand" @click="closeNavigation"><img src="/pixel/lens.svg" width="38" height="38" alt=""><span><b lang="en">ScamSense</b><small>求职判断力训练室</small></span></a>
    <button id="nav-toggle" class="mobile-menu icon-button" :aria-label="menu?'收起导航':'展开导航'" aria-controls="main-nav" :aria-expanded="menu" @click="menu=!menu"><component :is="menu?X:Menu" :size="20" aria-hidden="true"/></button>
    <nav id="main-nav" :class="['mast-nav',{open:menu}]" aria-label="主导航"><a v-for="n in nav" :key="n.page" :href="`#/${n.page}`" :class="{active:navPage===n.page}" :aria-current="r.page===n.page?'page':navPage===n.page?'location':undefined" @click="closeNavigation"><component :is="n.icon" :size="16" aria-hidden="true"/>{{n.label}}</a></nav>
    <span class="edition"><i aria-hidden="true"></i> CAMPUS EDITION</span>
  </div></header><div class="workspace">
  <main id="main-content" tabindex="-1"><div v-if="error" class="notice global-error" role="alert"><div><b>暂时无法完成操作</b><p>{{error}}</p></div><button v-if="current" class="icon-button" aria-label="重试加载" @click="load()"><RefreshCw :size="16"/></button><button class="icon-button" aria-label="关闭提示" @click="error='' "><X :size="16"/></button></div>
    <div v-if="classroom && (r.page==='desk' || storyDesk)" class="notice" role="status"><ShieldCheck :size="18"/><div><b>班级训练</b><p>{{invited?'已读取邀请。点击下方按钮进入自己的训练。':'新建训练请使用组织者发给你的班级邀请链接；已有训练仍可从训练记录进入。'}}</p><p>{{storyDesk?'剧情结局保存后，模型会根据本局选择评分。':'对话将交给模型处理，请只使用虚构资料。'}}</p></div></div>
    <DialogueDesk v-if="r.page==='desk'" :resume="!!latestDialogue" :starting="starting" @start="role=>start('dialogue',role)"/>
    <Desk v-else-if="storyDesk" :resume="!!latestStory" :starting="starting" @start="start('story')"/>
    <template v-else-if="r.page==='archive'"><div class="page-intro"><div class="eyebrow"><span></span> SESSION ARCHIVE</div><div class="title-line"><h1>训练记录</h1><button class="btn primary small" :disabled="starting" @click="start('dialogue', 'wang', true)"><Plus :size="16"/>新建训练</button></div><p>继续未结束的练习，或回看已归档的判断依据。仅列出本浏览器的训练。</p></div><div v-if="!records.length" class="panel empty-state"><span class="empty-icon"><FolderClock :size="28"/></span><h2>还没有训练记录</h2><p>从一条校园群招聘消息开始，你作出的选择会保存在这里。</p><button class="btn primary" :disabled="starting" @click="start()">开始第一场训练 <ArrowRight :size="16"/></button></div><div v-else class="archive-list"><a v-for="item in records" :key="item.id" :href="recordUrl(item)" class="archive-row panel"><span class="archive-icon"><FolderClock :size="21"/></span><span class="archive-info"><b>{{item.title||scene}}</b><small>{{dateText(item.created)}} · {{item.count}}{{item.mode==='story'?' 次选择':' 条消息'}}<template v-if="item.lastScene"> · {{item.lastScene}}</template></small></span><span class="stage-pill">{{item.mode==='story'?(item.closed?'结局回看':'继续剧情'):(item.closed?'已归档':stages[item.stage])}}</span><ChevronRight :size="16"/></a></div></template>
    <template v-else-if="r.page==='sample'"><iframe title="只读示例：核实转发消息的来源" class="sample-frame" src="./fieldnote.html?embed=1" :style="{height:sampleHeight+'px'}" @load="fitSample"></iframe></template>
    <template v-else-if="r.page==='guide'"><div class="page-intro"><div class="eyebrow"><span></span> USER HANDBOOK</div><h1>训练指南</h1><p>先了解什么会留下证据，再决定下一步。</p></div><div class="guide-lead"><ShieldCheck :size="29"/><div><b>不是猜谁在说谎，而是找到判断的依据。</b><p>角色说过什么、你问过什么，以及你得出了什么结论，是三件不同的事。</p></div></div><details v-for="(g,i) in guides" :key="g.q" class="guide-item" :open="i===0"><summary>{{g.q}}<Plus :size="16"/></summary><p>{{g.a}}</p></details><div class="report-end"><a href="#/sample" class="btn light">看一份示例复盘</a><a href="#/desk" class="btn primary">回到工作台 <ArrowRight :size="16"/></a></div></template>
    <div v-else-if="loading" class="panel empty-state" role="status">正在打开本场训练…</div>
    <Story v-else-if="r.page==='story'&&session?.mode==='story'&&current" :key="session.id" :session="session" :record="current" @saved="accept"/>
    <Chat v-else-if="r.page==='chat'&&session&&session.mode!=='story'&&current" :key="session.id" :session="session" :record="current" :role="r.role" :target="r.target" :configured="config" :reload="()=>load(true)" @saved="accept" @check="check" @ended="locationToReview"/>
    <Review v-else-if="r.page==='review'&&session?.mode!=='story'&&session?.review" :report="session.review" :sid="session.id" :messages="session.messages"/>
    <a v-else href="#/desk" class="btn light"><ArrowLeft :size="15"/> 回到工作台</a>
    <footer class="page-foot"><span><i class="footer-bars" aria-hidden="true"></i>仅供模拟训练 · 不使用真实个人资料</span><span lang="en">SCAMSENSE / CAMPUS FIELD LAB</span></footer></main></div></div></template>
