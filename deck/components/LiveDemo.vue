<script setup lang="ts">
// Marks a live-demo moment on the slide and in the PDF/PPTX. The command is what to type.
defineProps<{ cmd: string, note?: string }>()
</script>

<template>
  <div class="live-demo">
    <span class="badge">LIVE DEMO</span>
    <code>$ {{ cmd }}</code>
    <span v-if="note" class="note">{{ note }}</span>
  </div>
</template>

<style scoped>
.live-demo { display: flex; align-items: center; gap: .6rem; flex-wrap: wrap; margin-top: .6rem;
  border: 2px solid var(--da-rubedo-text); border-radius: 6px; padding: .3rem .6rem; background: #2a1514; }
.badge { background: var(--da-rubedo); color: #fff; font-weight: 700; font-size: .7rem; letter-spacing: .1em; padding: .1rem .4rem; border-radius: 3px; }
code { color: #fff; background: transparent !important; font-size: .85rem; }
.note { color: var(--da-muted); font-size: .75rem; }
</style>
