<script setup lang="ts">
import figures from '../figures.json'

const props = defineProps<{ id: string, compact?: boolean }>()
const p = figures.data.polls.find((x: any) => x.id === props.id)
</script>

<template>
  <div v-if="p" :class="{ compact: props.compact }">
    <p class="pq">{{ p.question }}</p>
    <ol><li v-for="o in p.options" :key="o">{{ o }}</li></ol>
    <p v-if="!props.compact" class="hint">Hands up instead: I'll read out the options.</p>
  </div>
</template>

<style scoped>
.pq { font-weight: 600; margin: .2rem 0 .4rem; }
ol { margin: 0; padding-left: 1.2rem; }
.hint { color: var(--da-muted); font-size: .7rem; }
.compact { font-size: .68rem; line-height: 1.2; }
.compact li { margin: 0; }
.compact .pq { margin: 0 0 .2rem; }
</style>
