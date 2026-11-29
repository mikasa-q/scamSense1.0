<script setup lang="ts">
import {computed} from 'vue'
import type {DialogueCaseProgress} from '../data'

const props = defineProps<{progress: DialogueCaseProgress; archived?: boolean}>()
const latest = computed(() => props.progress.timeline[props.progress.timeline.length - 1])
const previous = computed(() => props.progress.timeline.slice(0, -1))
</script>

<template>
  <section v-if="latest" class="dialogue-case" aria-label="案情进展">
    <div aria-live="polite" aria-atomic="true">
      <small>案情进展 · {{ latest.source }}</small>
      <h3>{{ latest.title }}</h3>
      <p>{{ latest.text }}</p>
    </div>
    <p v-if="!archived" class="case-hint">{{ progress.hint }}</p>
    <details v-if="previous.length">
      <summary>回看前面的 {{ previous.length }} 条动态</summary>
      <ol>
        <li v-for="item in previous" :key="item.id">
          <small>{{ item.source }}</small><b>{{ item.title }}</b><p>{{ item.text }}</p>
        </li>
      </ol>
    </details>
  </section>
</template>

<style scoped>
.dialogue-case{background:#edf3ed;border-left:4px solid #537466;padding:12px 16px;color:#233e35}
.dialogue-case small,.dialogue-case summary{font-size:12px;font-weight:650;color:#405f51}
.dialogue-case h3{font-size:17px;margin:3px 0}
.dialogue-case p{font-size:14px;line-height:1.6;margin:3px 0}
.dialogue-case .case-hint{font-size:13px;color:#40594c}
.dialogue-case details{margin-top:7px}
.dialogue-case summary{cursor:pointer}
.dialogue-case ol{padding-left:20px;margin:10px 0 0;max-height:15rem;overflow:auto}
.dialogue-case li{padding:2px 0 7px}.dialogue-case li b{display:block;font-size:14px}
</style>
