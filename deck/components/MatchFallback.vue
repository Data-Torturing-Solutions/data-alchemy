<script setup lang="ts">
// Static version of the match-or-not game (real pairs exported by the pipeline).
import { computed, inject, type Ref } from 'vue'
import figures from '../figures.json'

const reveal = inject<Ref<boolean>>('workerReveal', computed(() => true))

const props = withDefaults(defineProps<{ ids?: string[] }>(), { ids: () => ['m1', 'm5', 'm3'] })
const pairs = figures.data.match.filter((m: any) => props.ids.includes(m.id))
</script>

<template>
  <table class="mf">
    <thead><tr><th>FSA (food hygiene)</th><th>Companies House</th><th>truth</th><th>matcher p</th></tr></thead>
    <tbody>
      <tr v-for="m in pairs" :key="m.id">
        <td>{{ m.left.text }}</td><td>{{ m.right.text }}</td>
        <td>{{ reveal ? m.truth : '?' }}</td><td>{{ reveal ? m.matcher_probability.toFixed(3) : '?' }}</td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
.mf { font-size: .62rem; line-height: 1.25; }
.mf td, .mf th { padding: .2rem .35rem; }
</style>
