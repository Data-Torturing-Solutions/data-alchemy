<script setup lang="ts">
// QR code for the audience page, drawn locally (no network, no third-party QR service),
// so it renders even when the venue wifi is down.
import { computed, onMounted, ref } from 'vue'
import QRCode from 'qrcode'
import { useNav, useSlideContext } from '@slidev/client'
import { isLocalWorker, joinUrl, roomCode } from './workerConfig'

const props = withDefaults(defineProps<{ size?: number }>(), { size: 220 })
const svg = ref('')
const url = ref('')
const room = computed(() => roomCode())
const { isPrintMode } = useNav()
const { $renderContext } = useSlideContext()
// The default join URL is the public worker (worker.config.json). Only when the worker URL was explicitly set to
// localhost (VITE_WORKER_URL / ?worker= for `wrangler dev`) would a printed/exported deck carry a QR no phone can
// open: then show a placeholder instead. In the live deck, a localhost URL gets a visible warning.
const printed = computed(() => isPrintMode.value || !['slide', 'presenter'].includes($renderContext.value))
const local = ref(false)
onMounted(async () => {
  local.value = isLocalWorker()
  url.value = joinUrl()
  svg.value = await QRCode.toString(url.value, { type: 'svg', margin: 1, errorCorrectionLevel: 'M',
    color: { dark: '#12203c', light: '#ffffff' } })
})
</script>

<template>
  <div class="join-qr">
    <template v-if="local && printed">
      <div class="qr placeholder" :style="{ width: `${props.size}px`, height: `${props.size}px` }">local rehearsal build: no public join link</div>
      <div class="join-text"><div>room <strong>{{ room }}</strong></div></div>
    </template>
    <template v-else>
      <!-- svg is generated locally by the qrcode library from our own URL -->
      <div class="qr" :style="{ width: `${props.size}px`, height: `${props.size}px` }" v-html="svg" />
      <div class="join-text">
        <div class="join-url">{{ url.replace(/^https?:\/\//, '') }}</div>
        <div>room <strong>{{ room }}</strong></div>
        <div v-if="local" class="warn">localhost worker: phones cannot open this. Unset VITE_WORKER_URL (or open the deck with ?worker=default)</div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.join-qr { display: flex; flex-direction: column; align-items: center; gap: .5rem; }
.qr { background: #fff; padding: 6px; border-radius: 6px; }
.qr :deep(svg) { width: 100%; height: 100%; }
.join-text { text-align: center; font-size: .85rem; color: var(--da-text); }
.placeholder { display: flex; align-items: center; justify-content: center; text-align: center; color: #12203c; font-size: .9rem; padding: 1rem; }
.warn { color: var(--da-fail); font-size: .65rem; }
.join-url { font-family: var(--slidev-code-font-family, monospace); color: var(--da-gold); word-break: break-all; }
</style>
