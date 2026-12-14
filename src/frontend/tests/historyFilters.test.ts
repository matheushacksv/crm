import { mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ActivityHistory from '~/components/ActivityHistory.vue'
import DealHistory from '~/components/DealHistory.vue'

function activity(id: number, due_date: string, done = false, due_time: string | null = null) {
  return {
    id,
    type: { id: 1, name: 'Ligação', icon: 'phone' },
    subject: `A${id}`,
    due_date,
    due_time,
    deal_id: 1,
    deal_name: 'Renovação',
    owner_name: null,
    done
  }
}

const ACTIVITIES = [
  activity(1, '2026-12-10'), // overdue
  activity(2, '2026-12-14', false, '09:00'), // overdue (time passed)
  activity(3, '2026-12-14', false, '18:00'), // today
  activity(4, '2026-12-20'), // later
  activity(5, '2026-12-01', true), // done, past
  activity(6, '2026-12-14', true) // done, today
]

type Wrapper = Awaited<ReturnType<typeof mountSuspended>>

const chips = (wrapper: Wrapper) => wrapper.findAll('[data-testid="filter-chip"]')
const chipTexts = (wrapper: Wrapper) => chips(wrapper).map(c => c.text().replace(/\s+/g, ' '))
const chip = (wrapper: Wrapper, label: string) => chips(wrapper).find(c => c.text().startsWith(label))!
const subjects = (wrapper: Wrapper) => wrapper.findAll('[data-testid="activity-row"]').map(r => r.find('[data-testid="activity-open"] span').text())

describe('activity history filters', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 14, 12, 0) })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  const mountHistory = (activities = ACTIVITIES) =>
    mountSuspended(ActivityHistory, { props: { activities }, global: { stubs: { ActivityModal: true } } })

  it('starts with every option on, counting each one', async () => {
    const wrapper = await mountHistory()

    expect(chipTexts(wrapper)).toEqual(['Abertas 4', 'Concluídas 2', 'Atrasadas 3', 'Hoje 2', 'Futuras 1'])
    expect(chips(wrapper).every(c => c.attributes('aria-pressed') === 'true')).toBe(true)
    expect(subjects(wrapper)).toEqual(['A1', 'A2', 'A3', 'A4', 'A5', 'A6'])
  })

  it('combines the status and the date filters', async () => {
    const wrapper = await mountHistory()

    await chip(wrapper, 'Concluídas').trigger('click')
    expect(chip(wrapper, 'Concluídas').attributes('aria-pressed')).toBe('false')
    expect(subjects(wrapper)).toEqual(['A1', 'A2', 'A3', 'A4'])
    expect(chipTexts(wrapper).slice(2)).toEqual(['Atrasadas 2', 'Hoje 1', 'Futuras 1'])

    await chip(wrapper, 'Futuras').trigger('click')
    await chip(wrapper, 'Atrasadas').trigger('click')
    expect(subjects(wrapper)).toEqual(['A3'])

    await chip(wrapper, 'Concluídas').trigger('click')
    expect(subjects(wrapper)).toEqual(['A3', 'A6'])
  })

  it('says when nothing matches, and hides the filters with no activity', async () => {
    const wrapper = await mountHistory()
    await chip(wrapper, 'Abertas').trigger('click')
    await chip(wrapper, 'Concluídas').trigger('click')
    expect(wrapper.text()).toContain('Nenhuma atividade com esses filtros.')

    const empty = await mountHistory([])
    expect(chips(empty)).toHaveLength(0)
    expect(empty.text()).toContain('Nenhuma atividade ainda.')
  })
})

describe('deal history filter', () => {
  const DEALS = [
    { id: 1, name: 'Aberto', value: '10.00', status: 'open', owner_name: null },
    { id: 2, name: 'Ganho', value: '20.00', status: 'won', owner_name: null },
    { id: 3, name: 'Perdido', value: '30.00', status: 'lost', owner_name: null },
    { id: 4, name: 'Outro ganho', value: '40.00', status: 'won', owner_name: null }
  ] as const

  const names = (wrapper: Wrapper) => wrapper.findAll('[data-testid="deal-row"] a').map(a => a.text())

  it('filters by status', async () => {
    const wrapper = await mountSuspended(DealHistory, { props: { deals: [...DEALS] } })

    expect(chipTexts(wrapper)).toEqual(['Abertos 1', 'Ganhos 2', 'Perdidos 1'])
    expect(names(wrapper)).toEqual(['Aberto', 'Ganho', 'Perdido', 'Outro ganho'])

    await chip(wrapper, 'Abertos').trigger('click')
    await chip(wrapper, 'Perdidos').trigger('click')
    expect(names(wrapper)).toEqual(['Ganho', 'Outro ganho'])

    await chip(wrapper, 'Ganhos').trigger('click')
    expect(wrapper.text()).toContain('Nenhum negócio com esses filtros.')

    await chip(wrapper, 'Perdidos').trigger('click')
    expect(names(wrapper)).toEqual(['Perdido'])
  })
})
