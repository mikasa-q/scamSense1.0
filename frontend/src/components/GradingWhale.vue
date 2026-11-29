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
    <img v-if="!missing" src="/story-art/reader.webp" width="768" height="352" fetchpriority="high" alt="蓝发少女头戴白色荷叶边发箍，鳍形耳饰旁系着蓝蝴蝶结。她在图书馆的落日窗前执笔批注手记。" @error="missing=true">
  </figure>
  <slot v-if="missing" />
</template>
<style scoped>
.grading-whale{margin:0;background:#2d2b41;border-block:2px solid #44364b;color:#fff2da}
.grading-whale figcaption{display:flex;align-items:flex-end;justify-content:space-between;flex-wrap:wrap;gap:5px 16px;padding:12px var(--scene-gutter,20px) 13px;background:linear-gradient(106deg,#282c46,#44354c 75%,#533d4a);border-bottom:2px solid #d9a678}
.whale-voice{padding-left:12px;border-left:3px solid #f7bd83}
.whale-voice small{display:flex;align-items:center;gap:6px;color:#efc89f;font:500 11px/1.4 var(--body);letter-spacing:.6px}
.whale-voice small span{font-family:var(--mono);letter-spacing:1px}
.whale-bubble{scroll-margin-block:16px;margin:3px 0 0;font:700 clamp(19px,2vw,26px)/1.35 var(--body);letter-spacing:.03em;color:#fff5e5}
.model-spinner{display:inline-block;width:.62em;height:.62em;margin-left:.55em;vertical-align:.05em;border:2px solid #8c7689;border-top-color:#ffe0ad;border-radius:50%;animation:none}
.grading-whale figcaption p{margin:0 0 2px;color:#e8d7ce;font:400 14px/1.5 var(--body)}.grading-whale figcaption strong{color:#fff1cf;font-family:var(--mono)}
.grading-whale img{display:block;width:100%;height:auto;aspect-ratio:24/11;image-rendering:auto}.no-art figcaption{border-bottom:0}
@media(min-width:1100px){.grading-whale img{image-rendering:pixelated}}
@media(max-width:520px){.grading-whale figcaption{align-items:flex-start;flex-direction:column;gap:4px;padding-block:9px}.whale-voice{padding-left:9px}.whale-voice small{font-size:10px}.grading-whale figcaption p{padding-left:12px;margin:0;font-size:12px}}
@media(prefers-reduced-motion:no-preference){.model-spinner{animation:whale-thinks 1.15s linear infinite}@keyframes whale-thinks{to{transform:rotate(360deg)}}}
</style>
