<script setup lang="ts">
// Marks a live-demo moment on the slide and in the PDF/PPTX. The command is what to type.
// `rec` names a recording in public/demos/<rec>.cast (scripts/record_demos.py): the ▶ button replays
// that real run in the slide, offline too (the PWA precaches it), if the live command misbehaves.
import { nextTick, onBeforeUnmount, ref } from 'vue'
import 'asciinema-player/dist/bundle/asciinema-player.css'

const props = defineProps<{ cmd: string, note?: string, rec?: string }>()
const open = ref(false)
const host = ref<HTMLElement | null>(null)
const shell = ref<HTMLElement | null>(null)
let player: { dispose(): void } | null = null

async function play() {
  if (!props.rec) return
  open.value = true
  await nextTick()
  const AsciinemaPlayer = await import('asciinema-player')
  player = AsciinemaPlayer.create(`${import.meta.env.BASE_URL}demos/${props.rec}.cast`, host.value!, {
    autoPlay: true, fit: 'both', theme: 'monokai', terminalFontSize: '15px', idleTimeLimit: 10,
  })
  shell.value?.focus()
}
function close() {
  player?.dispose()
  player = null
  open.value = false
}
onBeforeUnmount(close)
</script>

<template>
  <div class="live-demo">
    <span class="badge">LIVE DEMO</span>
    <code>$ {{ cmd }}</code>
    <span v-if="note" class="note">{{ note }}</span>
    <button v-if="rec" class="rec" title="Play the recorded run of this command" @click.stop="play">▶ recording</button>
  </div>
  <Teleport to="body">
    <!-- keys stay in the player (space = pause, . / , = step) instead of moving the slides; Esc closes -->
    <div v-if="open" ref="shell" class="rec-shell" tabindex="-1" @keydown.stop="e => e.key === 'Escape' && close()"
         @click.self="close">
      <div class="rec-box">
        <div class="rec-bar">recorded run: <b>$ {{ cmd }}</b><button @click="close">close (Esc)</button></div>
        <div ref="host" class="rec-player" />
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.live-demo { display: flex; align-items: center; gap: .6rem; flex-wrap: wrap; margin-top: .6rem;
  border: 2px solid var(--da-rubedo-text); border-radius: 6px; padding: .3rem .6rem; background: #2a1a2c; }
.badge { background: var(--da-rubedo); color: #fff; font-weight: 700; font-size: .7rem; letter-spacing: .1em; padding: .1rem .4rem; border-radius: 3px; }
code { color: #fff; background: transparent !important; font-size: .85rem; }
.note { color: var(--da-muted); font-size: .75rem; }
.rec { margin-left: auto; font-size: .65rem; color: var(--da-muted); border: 1px solid #5b4a5e; border-radius: 3px;
  padding: .05rem .35rem; background: transparent; cursor: pointer; }
.rec:hover { color: #fff; border-color: var(--da-rubedo-text); }
@media print { .rec { display: none; } }
.rec-shell { position: fixed; inset: 0; z-index: 1000; background: #0b1322; display: flex;
  align-items: center; justify-content: center; outline: none; }
.rec-box { width: min(94vw, 167vh); height: min(53vw, 94vh); display: flex; flex-direction: column; }
.rec-bar { display: flex; align-items: center; gap: .6rem; color: #cbd5e1; font-size: 15px; padding: 0 0 6px; }
.rec-bar b { color: #e8b54a; font-family: ui-monospace, Consolas, monospace; }
.rec-bar button { margin-left: auto; color: #cbd5e1; background: transparent; border: 1px solid #475569;
  border-radius: 4px; padding: 2px 10px; cursor: pointer; }
.rec-player { flex: 1; min-height: 0; }
</style>
