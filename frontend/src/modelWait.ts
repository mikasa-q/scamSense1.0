import {computed, onBeforeUnmount, onMounted, ref, watch} from 'vue'

export const MODEL_WAIT_MS = 120_000
export class ModelResultPending extends Error {}

// Reuse the original wall-clock deadline after a refresh or a suspended tab.
export function useModelWait() {
  const deadline = ref(0)
  const waiting = ref(false)
  const expired = computed(() => deadline.value > 0 && !waiting.value)
  let timer = 0

  function update() {
    clearTimeout(timer)
    const remaining = deadline.value - Date.now()
    waiting.value = remaining > 0
    if (waiting.value) timer = window.setTimeout(update, remaining)
  }
  function waitUntil(value: number) {
    deadline.value = value
    update()
  }
  onMounted(() => document.addEventListener('visibilitychange', update))
  onBeforeUnmount(() => {
    clearTimeout(timer)
    document.removeEventListener('visibilitychange', update)
  })
  return {waiting, expired, deadline, waitUntil}
}

// A delayed poll must never replace the result of a later attempt.
export function useModelRecovery<T>(enabled: () => boolean, read: () => Promise<T>, accept: (result: T) => void) {
  watch(enabled, (needed, _, onCleanup) => {
    if (!needed) return
    let active = true
    let timer = window.setTimeout(recover, 2000)
    async function recover() {
      try {
        const result = await read()
        if (active) accept(result)
      } catch { /* The next read can recover a saved result after a disconnect. */ }
      if (active) timer = window.setTimeout(recover, 2000)
    }
    onCleanup(() => {
      active = false
      clearTimeout(timer)
    })
  }, {immediate: true})
}
