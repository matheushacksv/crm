import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import DealActivityIcon from '~/components/DealActivityIcon.vue'
import type { BoardDeal } from '~/utils/dealCard'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

function day(offset: number) {
  const date = new Date()
  date.setDate(date.getDate() + offset)
  return isoDate(date)
}

function deal(next_activity_date: string | null, next_activity_time: string | null = null): BoardDeal {
  return {
    id: 5,
    name: 'Implantação',
    value: '0.00',
    stage_id: 1,
    person_id: null,

    person_name: null,
    corporation_id: null,

    corporation_name: null,
    owner_name: null,
    tags: [],
    stage_changed_at: null,
    next_activity_date,
    next_activity_time,
    created_at: '2026-12-10T12:00:00Z',
    updated_at: '2026-12-10T12:00:00Z'
  }
}

async function mountIcon(value: BoardDeal) {
  const opened: unknown[] = []
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealActivityIcon, {
    deal: value,
    onOpen: () => opened.push(true)
  }))), { attachTo: document.body })
  return { wrapper, opened }
}

function icon() {
  return document.querySelector<HTMLButtonElement>('[data-testid="deal-activity-icon"]')!
}

async function openList() {
  icon().dispatchEvent(new PointerEvent('pointerenter', { pointerType: 'mouse' }))
  await new Promise(resolve => setTimeout(resolve, 200)) // the hover open delay
  await flushPromises()
  return document.querySelector('[data-testid="deal-activity-list"]')!
}

describe('deal activity icon', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it.each([
    [null, 'none', 'text-warning', 'Sem atividade agendada'],
    [day(-1), 'overdue', 'text-error', 'Atividade atrasada'],
    [day(0), 'today', 'text-success', 'Atividade para hoje'],
    [day(1), 'later', 'text-muted', 'Próxima atividade agendada']
  ])('next activity on %s is %s', async (date, status, color, label) => {
    await mountIcon(deal(date))

    expect(icon().dataset.status).toBe(status)
    expect(icon().classList).toContain(color)
    expect(icon().getAttribute('aria-label')).toBe(label)
  })

  it('lists up to 3 open activities, the most overdue first, when hovered', async () => {
    request.mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [{ id: 1, type: { id: 1, name: 'Ligação', icon: 'phone' }, subject: 'Ligar para Ana', due_date: day(0), due_time: '23:59:00' }]
    })
    const { opened } = await mountIcon(deal(day(0), '23:59:00'))

    const list = await openList()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query: { deal_id: 5, done: false, ordering: 'due', page_size: 3 } })
    expect(list.textContent).toContain('Ligar para Ana')
    expect(list.textContent).toContain('Hoje 23:59')
    expect(list.querySelector('a')!.getAttribute('href')).toBe('/deals/5')
    expect(opened).toEqual([true])
  })

  it('says when there is no pending activity', async () => {
    request.mockResolvedValue({ count: 0, next: null, previous: null, results: [] })
    await mountIcon(deal(null))

    expect((await openList()).textContent).toContain('Nenhuma atividade agendada.')
  })

  it('shows the error when loading fails', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountIcon(deal(null))

    expect((await openList()).querySelector('.text-error')).not.toBeNull()
  })
})
