<script setup lang="ts">
import {ArrowRight, BookOpenText, ChevronRight, Clock3, Save, Split, UsersRound} from 'lucide-vue-next'
import {roles, type Role} from '../data'
import CaseArt from './CaseArt.vue'
import Portrait from './Portrait.vue'
defineProps<{resume:boolean; starting:boolean}>()
const emit=defineEmits<{start:[fresh?:boolean]}>()
const cast:Role[]=['wang','chen','lin']
const steps=[['进入现场','读场景，听当事人怎么说'],['选择行动','决定去见谁、要不要交资料'],['形成判断','选出此刻愿意采信的依据'],['复盘选择','先看结局，再沿引用回看']]
</script>
<template>
  <header class="page-intro desk-intro">
    <div><div class="eyebrow"><span></span> CAMPUS FIELD LAB <i>/</i> TRAINING DESK</div><h1>训练工作台</h1></div>
    <p>在虚构的求职现场，练习提问、核实与判断。</p>
  </header>
  <section class="case-file" aria-labelledby="case-title">
    <div class="case-banner"><div class="banner-content">
      <div class="banner-meta"><span class="case-id">CASE <b>01</b></span><span class="case-type">分支剧情</span></div>
      <h2 id="case-title">那张被裁掉<span>页脚的海报</span></h2>
      <p>班群里多了一张实习海报，下面跟着一张顾问名片。<br class="desktop-break">当天晚上，有人开始收面试占位费。你和王宇还赶得及核实吗？</p>
      <div class="banner-actions"><button type="button" class="btn play-btn" :disabled="starting" @click="emit('start')"><span class="pixel-play" aria-hidden="true"></span>{{starting?'正在进入…':resume?'继续训练':'进入训练'}}</button><button v-if="resume" type="button" class="btn light" :disabled="starting" @click="emit('start',true)">另开新剧情</button><a href="#/guide" class="banner-link"><BookOpenText :size="15" aria-hidden="true"/>训练指南<ChevronRight :size="13" aria-hidden="true"/></a></div>
    </div><CaseArt/></div>
    <div class="micro-row"><span><UsersRound/>3 位联系人</span><span><Split/>6 个结局</span><span><Clock3/>不限时</span><span class="save-indicator"><Save/>随选择存档</span></div>
  </section>
  <section class="desk-section" aria-labelledby="cast-title"><header class="section-head"><div class="section-label"><span class="chapter-no" aria-hidden="true">01</span><div><div class="eyebrow">CHARACTER FILES</div><h2 id="cast-title">本场联系人</h2></div></div><small>不同选择会遇到不同的人</small></header>
    <div class="contact-grid"><article v-for="(k,i) in cast" :key="k" :class="['contact-card','person-'+k]"><span class="file-no" aria-hidden="true">ID / 0{{i+1}}</span><div class="contact-top"><Portrait :role="k"/><div class="person-meta"><h3>{{roles[k].name}}</h3><span>{{roles[k].job}}</span></div></div><p class="card-desc">{{roles[k].intro}}</p></article></div>
  </section>
  <section class="desk-section" aria-labelledby="steps-title"><header class="section-head"><div class="section-label"><span class="chapter-no" aria-hidden="true">02</span><div><div class="eyebrow">HOW TO PLAY</div><h2 id="steps-title">一次训练怎么进行</h2></div></div><a href="#/archive" class="text-link">训练记录 <ArrowRight :size="14" aria-hidden="true"/></a></header>
    <ol class="steps"><li v-for="([title,text],i) in steps" :key="title" class="step"><span class="step-key" aria-hidden="true">0{{i+1}}</span><div><b>{{title}}</b><p>{{text}}</p></div></li></ol>
  </section>
</template>
