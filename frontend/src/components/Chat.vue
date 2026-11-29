<script setup lang="ts">
import {computed,nextTick,watch} from 'vue'
import {ChevronRight, ArrowLeft} from 'lucide-vue-next'
import {keys,roles,scene,timeText,type Role,type Session} from '../data'
import Portrait from './Portrait.vue'
import RegistrationPanel from './RegistrationPanel.vue'
const props=defineProps<{session:Session; role:Role; target:number}>()
const messages=computed(()=>props.session.messages.filter(m=>m.role===props.role))
watch(()=>[props.role,props.target,props.session],async()=>{await nextTick();if(props.target)document.getElementById(`msg-${props.target}`)?.scrollIntoView({block:'nearest'})},{immediate:true})
</script>
<template>
  <div class="page-intro"><div class="eyebrow"><span></span> PRIVATE CHANNELS / ARCHIVE</div><h1>{{scene}}</h1><p>旧版私聊 · 只读回看。对话、登记和原有复盘按当时的记录展示，不重新评分。</p></div>
  <div class="chat-layout"><aside class="roster panel"><div class="panel-label">联系人 <span>03</span></div>
    <a v-for="k in keys" :key="k" :href="`#/chat/${session.id}/${k}`" :class="['roster-row',{selected:k===role}]"><Portrait :role="k"/><span><b>{{roles[k].name}}</b><small>{{roles[k].job}}</small></span><ChevronRight :size="15"/></a></aside>
    <section class="thread panel"><div class="thread-head"><Portrait :role="role"/><div><b>{{roles[role].name}}</b><small>{{roles[role].job}}</small></div><span class="neutral-pill">只读回看</span></div>
      <div class="thread-scroll" aria-label="私聊记录"><p v-if="!messages.length" class="muted">这个联系人没有已保存的对话。</p>
        <div v-for="m in messages" :id="`msg-${m.id}`" :key="m.id" :class="['message',m.speaker,{highlight:target===m.id}]"><small>{{m.speaker==='user'?'你':roles[role].name}} · {{timeText(m.created)}}</small><p>{{m.body}}</p></div></div>
      <RegistrationPanel v-if="role==='chen'&&session.registered" :registration="session.registration" :sid="session.id" closed locked/>
      <a class="thread-return" :href="session.review ? `#/review/${session.id}` : '#/archive'"><ArrowLeft :size="15"/>{{session.review?'返回本场复盘':'返回训练记录'}}</a></section></div>
</template>
