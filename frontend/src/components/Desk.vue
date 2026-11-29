<script setup lang="ts">
import {ArrowRight, ArrowUpRight, BookOpenText, Clock3, FileSearch, ListChecks, MessagesSquare, Split, UsersRound} from 'lucide-vue-next'
import {roles, type Role} from '../data'
import CaseArt from './CaseArt.vue'
import Portrait from './Portrait.vue'
defineProps<{resume:boolean; starting:boolean}>()
const emit=defineEmits<{start:[]}>()
const cast:Role[]=['wang','chen','lin']
const steps=[{title:'进入现场',text:'读场景，听当事人怎么说',icon:MessagesSquare},{title:'选择行动',text:'决定去见谁、要不要交资料',icon:FileSearch},{title:'形成判断',text:'选出此刻愿意采信的依据',icon:ListChecks},{title:'复盘选择',text:'先看结局，再沿引用回看',icon:BookOpenText}]
</script>
<template>
  <div class="page-intro"><div class="eyebrow"><span></span> TRAINING DESK</div><h1>训练工作台</h1><p>在虚构的求职现场，练习提问、核实与判断。</p></div>
  <section class="case-banner" aria-labelledby="case-title"><div class="banner-content"><div class="banner-meta"><span class="live-tag"><i></i> 分支剧情</span><span>CASE FILE &nbsp; / &nbsp; 001</span></div><h2 id="case-title">那张被裁掉页脚的海报</h2><p>王宇转来一张实习海报，顾问的名片跟在后面。<br>你会把模拟项目交给谁，又凭什么相信这条消息？</p><div class="banner-actions"><button class="btn acid" :disabled="starting" @click="emit('start')">{{starting?'正在进入…':resume?'继续训练':'进入训练'}}<ArrowRight :size="17"/></button><a href="#/guide" class="banner-link"><BookOpenText :size="16"/> 训练指南 <ArrowUpRight :size="13"/></a></div></div><CaseArt/><span class="banner-folio">SS—FIELD LAB &nbsp; / &nbsp; VOL. 01</span></section>
  <div class="micro-row"><span><UsersRound/>3 位联系人</span><i></i><span><Split/>4 个结局</span><i></i><span><Clock3/>不限时 · 可续玩</span></div>
  <section class="desk-section"><header class="section-head"><div><div class="eyebrow">01 &nbsp;/&nbsp; CONTACTS</div><h2>本场联系人</h2></div><small>不同选择会遇到不同的人</small></header><div class="contact-grid"><article v-for="k in cast" :key="k" class="contact-card"><span class="contact-top"><Portrait :role="k"/><span class="person-meta"><b>{{roles[k].name}}</b><small>{{roles[k].job}}</small></span></span><span class="card-desc">{{roles[k].intro}}</span></article></div></section>
  <section class="desk-section"><header class="section-head"><div><div class="eyebrow">02 &nbsp;/&nbsp; FIELD GUIDE</div><h2>一次训练怎么进行</h2></div><a href="#/archive" class="text-link">训练记录 <ArrowRight :size="14"/></a></header><div class="steps"><div v-for="(s,i) in steps" :key="s.title" class="step"><span class="step-icon"><component :is="s.icon" :size="19"/></span><div><small>STEP 0{{i+1}}</small><b>{{s.title}}</b><p>{{s.text}}</p></div></div></div></section>
</template>
