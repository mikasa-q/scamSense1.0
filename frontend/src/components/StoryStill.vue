<script setup lang="ts">
import {ref} from 'vue'
import {descriptionFor, type StoryCel} from '../storyArt'

defineProps<{cel:StoryCel}>()
const missing = ref<StoryCel>()
</script>

<template>
  <figure v-if="missing !== cel" class="scene-cel" :data-cel="cel">
    <img :src="`/story-art/${cel}.webp`" :alt="descriptionFor(cel)" width="768" height="280"
         @error="missing=cel">
  </figure>
</template>

<style scoped>
.scene-cel{margin:0;border-bottom:1px solid #9b8190;background:#c4a4a1;overflow:hidden}
.scene-cel img{display:block;width:100%;height:auto;aspect-ratio:768/280}
@media(prefers-reduced-motion:no-preference){
  .scene-cel img{animation:cel-develop 240ms ease-out}
  @keyframes cel-develop{from{opacity:.65}to{opacity:1}}
}
</style>
