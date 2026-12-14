import { flushPromises } from '@vue/test-utils'
import { mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import DealHoverCard from '~/components/DealHoverCard.vue'
import type { BoardDeal } from '~/utils/dealCard'

const DEAL: BoardDeal = {
  id: 16,
  name: 'Implantação CRM',
  value: '2500.75',
  stage_id: 1,
  person_id: null,

  person_name: null,
  corporation_id: 4,

  corporation_name: 'Acme SA',
  owner_name: null,
  tags: [],
  stage_changed_at: null,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z'
}

type Card = { enter: (deal: BoardDeal) => void, leave: () => void, close: () => void }

async function mountCard() {
  const wrapper = await mountSuspended(DealHoverCard, { props: { fields: ['value'] }, attachTo: document.body })
  vi.useFakeTimers()
  return wrapper.vm as unknown as Card
}

// The summary is teleported to <body>.
const summary = () => document.querySelector<HTMLElement>('[data-testid="deal-hover-card"]')

async function wait(ms: number) {
  vi.advanceTimersByTime(ms)
  await flushPromises()
}

describe('deal hover card', () => {
  beforeEach(() => {
    window.dispatchEvent(new MouseEvent('mousemove', { clientX: 120, clientY: 80 }))
  })

  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('opens after a short rest on a card, with a link to the deal', async () => {
    const card = await mountCard()

    card.enter(DEAL)
    await wait(300)
    expect(summary()).toBeNull()
    await wait(100)

    expect(summary()!.textContent).toContain('R$\u00A02.500,75')
    expect(document.querySelector('[data-testid="deal-hover-title"]')!.getAttribute('href')).toBe('/deals/16')
  })

  it('never opens when the pointer just passes over a card', async () => {
    const card = await mountCard()

    card.enter(DEAL)
    await wait(200)
    card.leave()
    await wait(1000)

    expect(summary()).toBeNull()
  })

  it('stays open while the pointer is over it and closes after it leaves', async () => {
    const card = await mountCard()
    card.enter(DEAL)
    await wait(400)

    card.leave()
    summary()!.dispatchEvent(new MouseEvent('mouseenter'))
    await wait(1000)
    expect(summary()).not.toBeNull()

    summary()!.dispatchEvent(new MouseEvent('mouseleave'))
    await wait(200)
    expect(summary()).toBeNull()
  })

  it('closes at once when asked (a drag starts)', async () => {
    const card = await mountCard()
    card.enter(DEAL)
    await wait(400)

    card.close()
    await flushPromises()

    expect(summary()).toBeNull()
  })
})
