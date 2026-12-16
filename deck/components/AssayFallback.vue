<script setup lang="ts">
// Static version of the assay guessing game (official vs pipeline, from the pipeline export).
import { computed, inject, type Ref } from 'vue'
import figures from '../figures.json'

const reveal = inject<Ref<boolean>>('workerReveal', computed(() => true))

const props = withDefaults(defineProps<{ id?: string }>(), { id: 'a1' })
const a = figures.data.assay_items.find((x: any) => x.id === props.id)
const fmt = (v: number) => v.toLocaleString('en-GB')
</script>

<template>
  <div v-if="a" class="af">
    <p class="q">{{ a.question }}</p>
    <template v-if="reveal">
      <p><span class="k">official</span> <strong>{{ fmt(a.official.value) }}</strong> {{ a.unit }} <span class="src">({{ a.official.source }})</span></p>
      <p><span class="k">our pipeline</span> <strong>{{ fmt(a.pipeline.value) }}</strong> <span class="src">({{ a.pipeline.note }})</span></p>
    </template>
    <template v-else>
      <p><span class="k">official</span> <strong>?</strong> {{ a.unit }}</p>
      <p><span class="k">our pipeline</span> <strong>?</strong></p>
      <p class="src">Take guesses by show of hands, then click "reveal answers" above.</p>
    </template>
  </div>
</template>

<style scoped>
.af p { margin: .25rem 0; }
.q { font-weight: 600; }
.k { display: inline-block; min-width: 7.5em; color: var(--da-gold); }
.src { color: var(--da-muted); font-size: .7rem; }
</style>
