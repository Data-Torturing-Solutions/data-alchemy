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
// A printed/exported deck (PDF, PPTX screenshots) built without VITE_WORKER_URL would carry a localhost QR that no
// phone can open: show a placeholder instead. In the live deck, a localhost URL gets a visible warning.
const printed = computed(() => isPrintMode.value || !['slide', 'presenter'].includes($renderContext.value))
const local = ref(false)
onMounted(async () => {
  local.value = isLocalWorker()
  url.value = joinUrl()
  svg.value = await QRCode.toString(url.value, { type: 'svg', margin: 1, errorCorrectionLevel: 'M',
    color: { dark: '#111111', light: '#ffffff' } })
})
</script>

<template>
  <div class="join-qr">
    <template v-if="local && printed">
      <div class="qr placeholder" :style="{ width: `${props.size}px`, height: `${props.size}px` }">join link announced on stage</div>
      <div class="join-text"><div>room <strong>{{ room }}</strong></div></div>
    </template>
    <template v-else>
      <!-- svg is generated locally by the qrcode library from our own URL -->
      <div class="qr" :style="{ width: `${props.size}px`, height: `${props.size}px` }" v-html="svg" />
      <div class="join-text">
        <div class="join-url">{{ url.replace(/^https?:\/\//, '') }}</div>
        <div>room <strong>{{ room }}</strong></div>
        <div v-if="local" class="warn">localhost: start the deck with VITE_WORKER_URL=https://&lt;worker-host&gt;</div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.join-qr { display: flex; flex-direction: column; align-items: center; gap: .5rem; }
.qr { background: #fff; padding: 6px; border-radius: 6px; }
.qr :deep(svg) { width: 100%; height: 100%; }
.join-text { text-align: center; font-size: .85rem; color: var(--da-text); }
.placeholder { display: flex; align-items: center; justify-content: center; text-align: center; color: #111; font-size: .9rem; padding: 1rem; }
.warn { color: var(--da-red, #e05a4f); font-size: .65rem; }
.join-url { font-family: var(--slidev-code-font-family, monospace); color: var(--da-gold); word-break: break-all; }
</style>
