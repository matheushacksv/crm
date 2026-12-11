<!-- One hover summary for the whole board. It opens where the pointer is and stays there, so the
     pointer can move into it (to click the title, and later the person, company...). -->
<template>
  <UPopover
    :open="open"
    :reference="anchor"
    :content="CONTENT"
    :ui="{ content: 'w-72 p-3' }"
    @update:open="(value: boolean) => value || close()"
  >
    <template #content>
      <div data-testid="deal-hover-card" @mouseenter="cancelClose" @mouseleave="scheduleClose">
        <DealTooltip v-if="deal" :deal="deal" :fields="fields" />
      </div>
    </template>
  </UPopover>
</template>

<script setup lang="ts">
import type { BoardDeal, DealTooltipField } from '~/utils/dealCard'

defineProps<{ fields: DealTooltipField[] }>()

const OPEN_DELAY = 400
const CLOSE_DELAY = 200 // time to cross the gap between the card and the summary
const CONTENT = {
  side: 'right' as const,
  align: 'start' as const,
  sideOffset: 12,
  // Opening must not steal the focus from the board (nor give it back on close).
  onOpenAutoFocus: (event: Event) => event.preventDefault(),
  onCloseAutoFocus: (event: Event) => event.preventDefault()
}

const deal = shallowRef<BoardDeal | null>(null)
const open = ref(false)
const anchor = shallowRef<{ getBoundingClientRect: () => DOMRect }>()
const pointer = { x: 0, y: 0 }
let openTimer: ReturnType<typeof setTimeout> | undefined
let closeTimer: ReturnType<typeof setTimeout> | undefined

function track(event: MouseEvent) {
  pointer.x = event.clientX
  pointer.y = event.clientY
}

onMounted(() => window.addEventListener('mousemove', track, { passive: true }))
onBeforeUnmount(() => {
  window.removeEventListener('mousemove', track)
  clearTimeout(openTimer)
  clearTimeout(closeTimer)
})

/** The pointer entered a card: open its summary at the pointer after a short rest. */
function enter(card: BoardDeal) {
  clearTimeout(openTimer)
  clearTimeout(closeTimer)
  openTimer = setTimeout(() => {
    const { x, y } = pointer
    anchor.value = { getBoundingClientRect: () => new DOMRect(x, y, 0, 0) }
    deal.value = card
    open.value = true
  }, OPEN_DELAY)
}

function leave() {
  clearTimeout(openTimer)
  scheduleClose()
}

function scheduleClose() {
  clearTimeout(closeTimer)
  closeTimer = setTimeout(close, CLOSE_DELAY)
}

function cancelClose() {
  clearTimeout(closeTimer)
}

function close() {
  clearTimeout(openTimer)
  clearTimeout(closeTimer)
  open.value = false
}

defineExpose({ enter, leave, close })
</script>
