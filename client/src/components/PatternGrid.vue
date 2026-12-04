<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const grid = ref<HTMLElement | null>(null)
const selected = ref<number[]>([])
const dragging = ref(false)
const pattern = computed(() => selected.value.join(''))
const linePoints = computed(() => selected.value.map((value) => {
  const index = value - 1
  return `${(index % 3) + 0.5},${Math.floor(index / 3) + 0.5}`
}).join(' '))

watch(() => props.modelValue, (value) => {
  const next = value.split('').map(Number).filter((item) => item >= 1 && item <= 9)
  if (next.join('') !== selected.value.join('')) selected.value = next
})

function addPoint(value: number) {
  if (selected.value.includes(value)) return
  selected.value = [...selected.value, value]
}

function publish() {
  emit('update:modelValue', pattern.value)
}

function nearestPoint(clientX: number, clientY: number): number | null {
  const bounds = grid.value?.getBoundingClientRect()
  if (!bounds) return null
  const x = clientX - bounds.left
  const y = clientY - bounds.top
  const cell = bounds.width / 3
  const column = Math.max(0, Math.min(2, Math.floor(x / cell)))
  const row = Math.max(0, Math.min(2, Math.floor(y / cell)))
  const centerX = (column + 0.5) * cell
  const centerY = (row + 0.5) * cell
  if (Math.hypot(x - centerX, y - centerY) > cell * 0.4) return null
  return row * 3 + column + 1
}

function start(event: PointerEvent) {
  if (event.button !== 0 && event.pointerType === 'mouse') return
  selected.value = []
  dragging.value = true
  grid.value?.setPointerCapture(event.pointerId)
  const point = nearestPoint(event.clientX, event.clientY)
  if (point) addPoint(point)
  event.preventDefault()
}

function move(event: PointerEvent) {
  if (!dragging.value) return
  const point = nearestPoint(event.clientX, event.clientY)
  if (point) addPoint(point)
  event.preventDefault()
}

function finish(event: PointerEvent) {
  if (!dragging.value) return
  dragging.value = false
  if (grid.value?.hasPointerCapture(event.pointerId)) grid.value.releasePointerCapture(event.pointerId)
  publish()
}

function chooseWithKeyboard(value: number) {
  if (dragging.value) return
  addPoint(value)
  publish()
}
</script>

<template>
  <div ref="grid" class="pattern-grid" role="group" aria-label="Patrón de acceso de nueve puntos" @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="finish">
    <svg class="pattern-lines" viewBox="0 0 3 3" aria-hidden="true"><polyline v-if="selected.length" :points="linePoints" /></svg>
    <button v-for="value in 9" :key="value" class="pattern-dot" :class="{ selected: selected.includes(value), next: dragging && selected.length === 0 }" type="button" :aria-label="`Punto ${value}${selected.includes(value) ? ', seleccionado' : ''}`" :aria-pressed="selected.includes(value)" @click="chooseWithKeyboard(value)"><span>{{ selected.includes(value) ? selected.indexOf(value) + 1 : '' }}</span></button>
  </div>
  <p class="pattern-count" aria-live="polite">{{ pattern.length }} de 6 puntos mínimos</p>
</template>

<style scoped>
.pattern-grid{position:relative;display:grid;grid-template-columns:repeat(3,1fr);width:min(100%,330px);aspect-ratio:1;margin:1rem auto;padding:5%;border:1px solid #d9e4df;border-radius:22px;background:radial-gradient(circle at 50% 46%,#f8fbf9,#edf3ef);touch-action:none;user-select:none;overflow:hidden}.pattern-lines{position:absolute;inset:5%;width:90%;height:90%;pointer-events:none;overflow:visible}.pattern-lines polyline{fill:none;stroke:#d6a54b;stroke-width:.075;stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}.pattern-dot{position:relative;z-index:1;display:grid;place-items:center;width:100%;height:100%;padding:0;border:0;background:transparent;cursor:pointer;touch-action:none}.pattern-dot::before{content:"";width:18px;height:18px;border:2px solid #507260;border-radius:50%;background:#fff;box-shadow:0 2px 8px #173a2c20;transition:transform .18s,background .18s,border-color .18s}.pattern-dot.selected::before{transform:scale(1.35);border-color:#153b50;background:#d6a54b}.pattern-dot span{position:absolute;color:#102f43;font:600 .62rem 'DM Mono',monospace}.pattern-dot:focus-visible{outline:2px solid #c08c32;outline-offset:-6px;border-radius:16px}.pattern-count{margin:0;text-align:center;color:#76857e;font-size:.8rem}
</style>
