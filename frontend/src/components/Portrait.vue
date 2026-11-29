<script setup lang="ts">
import type {Role} from '../data'
defineProps<{role:Role}>()
</script>
<template><img class="portrait" :src="`/pixel/portrait-${role}.png`" width="40" height="40" alt="" draggable="false"></template>
