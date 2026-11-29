<script setup lang="ts">
import {ref} from 'vue'

defineProps<{steps:number}>()
const missing=ref(false), title=ref<HTMLHeadingElement>()
function focusStatus(){
  title.value?.focus({preventScroll:true})
  title.value?.scrollIntoView({block:'nearest',behavior:'instant'})
}
defineExpose({focusStatus})
</script>
<template>
  <figure :class="['grading-whale',{'no-art':missing}]">
    <figcaption role="status">
      <div class="whale-voice">
        <small><span lang="en">DeepSeek</span></small>
        <h3 ref="title" tabindex="-1" class="whale-bubble">大肥鱼正在判断<span class="model-spinner" aria-hidden="true"></span></h3>
      </div>
      <p>正在翻看你这局的 <strong>{{ steps }}</strong> 次选择。</p>
    </figcaption>
    <img v-if="!missing" src="/story-art/deepseek-reader.jpg" width="550" height="977" fetchpriority="high"
         alt="大肥鱼是一位挥手的蓝发少女，戴着白色荷叶边发箍，身穿深蓝色连衣裙，身后露出蓝色鱼尾。" @error="missing=true">
  </figure>
  <slot v-if="missing" />
</template>
<style scoped>
.grading-whale{display:flex;align-items:center;justify-content:space-evenly;gap:12px;margin:0;padding:12px clamp(10px,3vw,32px);background:linear-gradient(100deg,#eff1f9,#fdfdfd 66%);border-block:1px solid #c6cada;color:#303951}
.grading-whale figcaption{min-width:0}
.whale-voice{padding-left:12px;border-left:3px solid #7287ae}
.whale-voice small{display:block;color:#526487;font:600 12px/1.4 var(--body)}
.whale-voice small span{font-family:var(--mono);letter-spacing:1px}
.whale-bubble{scroll-margin-block:16px;margin:4px 0 0;font:700 clamp(18px,2vw,26px)/1.4 var(--body);color:#303951}
.model-spinner{display:inline-block;width:.62em;height:.62em;margin-left:.4em;vertical-align:.05em;border:2px solid #cbd2df;border-top-color:#526b99;border-radius:50%;animation:none}
.grading-whale figcaption p{margin:10px 0 0 15px;color:#515e73;font:400 14px/1.6 var(--body)}
.grading-whale figcaption strong{font-family:var(--mono)}
.grading-whale img{display:block;flex:none;width:clamp(90px,22vw,152px);height:auto;object-fit:contain;image-rendering:auto}
.grading-whale.no-art{justify-content:flex-start;padding-block:16px}
@media(max-width:520px){.grading-whale{gap:8px}.whale-voice{padding-left:8px}.grading-whale figcaption p{margin-left:11px;font-size:12px}}
@media(prefers-reduced-motion:no-preference){.model-spinner{animation:whale-thinks 1.15s linear infinite}@keyframes whale-thinks{to{transform:rotate(360deg)}}}
</style>
