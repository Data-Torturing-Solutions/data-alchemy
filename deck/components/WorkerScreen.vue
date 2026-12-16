<script setup lang="ts">
// Embeds a live audience screen from the Cloudflare Worker (/screen/<widget>) in an iframe.
// Falls back to the static slot content when the worker is unreachable, in print/PDF export,
// and in the overview / presenter "next slide" previews (so we never load dozens of iframes).
// &brand=0 hides the worker's own Assize corner mark: the slide footer already carries the logo.
import { computed, onMounted, provide, ref } from 'vue'
import { useNav, useSlideContext } from '@slidev/client'
import { roomCode, workerBase, workerReachable } from './workerConfig'

const props = withDefaults(defineProps<{ widget: 'join' | 'poll' | 'match' | 'assay' | 'qa', height?: string, extra?: string }>(),
  { height: '330px', extra: '' })
const { isPrintMode } = useNav()
const { $renderContext } = useSlideContext()
const state = ref<'checking' | 'online' | 'offline'>('checking')
const live = computed(() => !isPrintMode.value && ['slide', 'presenter'].includes($renderContext.value))
const src = computed(() => `${workerBase()}/screen/${props.widget}?room=${encodeURIComponent(roomCode())}&theme=dark&brand=0${props.extra}`)

async function check() {
  state.value = 'checking'
  state.value = (await workerReachable()) ? 'online' : 'offline'
}
onMounted(() => { if (live.value) check(); else state.value = 'offline' })

// Games must not show their answers before the audience has voted. In the live deck the fallback hides
// truth / official / pipeline values until the presenter clicks "reveal"; printed exports (PDF, PPTX
// screenshots, overview) show them, because by then the talk is over.
const revealed = ref(false)
provide('workerReveal', computed(() => revealed.value || !live.value))
</script>

<template>
  <div class="worker-screen" :style="{ height: props.height }">
    <iframe v-if="live && state === 'online'" :src="src" :title="`audience ${props.widget}`" loading="eager"
            referrerpolicy="no-referrer" />
    <div v-else class="fallback">
      <div class="fallback-tag">
        <span v-if="state === 'checking'">connecting to audience screen&hellip;</span>
        <span v-else-if="live">audience screen offline &middot; <button @click="check">retry</button>
          &middot; <button @click="revealed = !revealed">{{ revealed ? 'hide answers' : 'reveal answers' }}</button></span>
        <span v-else>audience screen: {{ props.widget }} (live in the talk)</span>
      </div>
      <!-- nothing but the tag while checking: the offline answers must not flash up on the projector -->
      <slot v-if="state !== 'checking'" />
    </div>
  </div>
</template>

<style scoped>
.worker-screen { width: 100%; border: 1px solid var(--da-lead-3); border-radius: 8px; overflow: hidden; background: var(--da-panel); }
iframe { width: 100%; height: 100%; border: 0; background: transparent; }
.fallback { height: 100%; padding: .6rem .9rem; overflow: hidden; font-size: .8rem; line-height: 1.35; }
.fallback-tag { font-size: .65rem; text-transform: uppercase; letter-spacing: .08em; color: var(--da-muted); margin-bottom: .4rem; }
.fallback-tag button { color: var(--da-gold); text-decoration: underline; }
</style>
