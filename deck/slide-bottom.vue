<script setup lang="ts">
// Per-slide bottom layer (slide-bottom.vue, so the slide frontmatter is available; a global-bottom layer
// sits outside the slide and never saw it). Footer strip: the five steps of the opus, current one lit.
// Set `stage: nigredo|albedo|citrinitas|rubedo|assay` in a slide's frontmatter.
// Also the small Assize Data mark in the bottom-right corner of content slides. Section dividers and slides
// with `brand: large` (title, speaker, closing: they carry the full lock-up) leave it out.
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
const showMark = computed(() => {
  const fm = ($frontmatter as any) || {}
  return fm.layout !== 'section' && fm.brand !== 'large' && fm.brand !== false
})
</script>

<template>
  <div v-if="current" class="stage-strip" :aria-label="`stage: ${current}`">
    <span v-for="s in stages" :key="s.key" :class="s.cls" :style="s.key === current ? { opacity: 1 } : {}" />
  </div>
  <div v-if="showMark" class="assize-mark" aria-label="Assize Data">
    <img src="/assize-logo-dark.svg" alt="">
    <span>Assize Data</span>
  </div>
</template>
