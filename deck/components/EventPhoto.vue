<script setup lang="ts">
// A cropped photo with a fallback: if the file is missing (e.g. a fork that removed it), the slide shows a styled
// text panel (`label`) instead of a broken image, and the caption is left out. scripts/build_pptx.py does the same.
// `crop` = "left,top,right,bottom" as fractions of the image (0..1); the box keeps the crop's aspect ratio.
import { computed, ref } from 'vue'

const props = withDefaults(defineProps<{
  src: string
  alt?: string
  label?: string
  caption?: string
  crop?: string
  width?: string
  ratio?: number // width / height of the source image
}>(), { alt: '', label: '', caption: '', crop: '0,0,1,1', width: '100%', ratio: 4 / 3 })

const failed = ref(false)
const c = computed(() => props.crop.split(',').map(Number))
const box = computed(() => {
  const [l, t, r, b] = c.value
  return { width: props.width, aspectRatio: String(((r - l) * props.ratio) / (b - t)) }
})
const img = computed(() => {
  const [l, t, r, b] = c.value
  return { width: `${100 / (r - l)}%`, height: `${100 / (b - t)}%`,
    left: `${(-l / (r - l)) * 100}%`, top: `${(-t / (b - t)) * 100}%` }
})
</script>

<template>
  <figure class="event-photo">
    <div class="frame" :style="box">
      <img v-if="!failed" :src="src" :alt="alt" :style="img" @error="failed = true">
      <div v-else class="placeholder" role="img" :aria-label="label">
        <span class="ph-label">{{ label }}</span>
        <span class="ph-note">photo not included in this copy of the deck</span>
      </div>
    </div>
    <figcaption v-if="caption && !failed">{{ caption }}</figcaption>
  </figure>
</template>

<style scoped>
.event-photo { margin: .3rem 0 0; }
.frame { position: relative; overflow: hidden; border-radius: 6px; border: 1px solid var(--da-lead-3); background: var(--da-lead-1); }
.frame img { position: absolute; max-width: none; }
.placeholder { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: .4rem; text-align: center; padding: 1rem;
  background: linear-gradient(135deg, var(--da-lead-1) 0%, var(--da-panel) 100%); border: 2px dashed var(--da-gold-deep); border-radius: 6px; }
.ph-label { color: var(--da-gold-light); font-size: 1.2rem; font-weight: 600; }
.ph-note { color: var(--da-muted); font-size: .65rem; }
figcaption { color: var(--da-muted); font-size: .6rem; margin-top: .2rem; text-align: right; }
</style>
