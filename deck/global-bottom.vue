<script setup lang="ts">
// Footer strip on every slide: the five steps of the opus, with the current one lit.
// Set `stage: nigredo|albedo|citrinitas|rubedo|assay` in a slide's frontmatter.
import { computed } from 'vue'
import { useSlideContext } from '@slidev/client'

const { $frontmatter } = useSlideContext()
const stages = [
  { key: 'nigredo', cls: 'n', label: 'Nigredo' },
  { key: 'albedo', cls: 'a', label: 'Albedo' },
  { key: 'citrinitas', cls: 'c', label: 'Citrinitas' },
  { key: 'rubedo', cls: 'r', label: 'Rubedo' },
  { key: 'assay', cls: 'g', label: 'Assay' },
]
const current = computed(() => ($frontmatter as any)?.stage as string | undefined)
</script>

<template>
  <div v-if="current" class="stage-strip" :aria-label="`stage: ${current}`">
    <span v-for="s in stages" :key="s.key" :class="s.cls" :style="s.key === current ? { opacity: 1 } : {}" />
  </div>
</template>
