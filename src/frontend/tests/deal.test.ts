import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DealPage from '~/pages/deals/[id].vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useRoute', () => () => ({ params: { id: '5' } }))

const PIPELINE = {
  id: 7,
  name: 'Vendas',
  stages: [
    { id: 1, name: 'Qualificação', position: 0 },
    { id: 2, name: 'Proposta', position: 1 },
    { id: 3, name: 'Fechamento', position: 2 }
  ]
}

const DEAL = {
  id: 5,
  name: 'Implantação',
  value: '15000.00',
  status: 'open',
  pipeline_id: 7,
  stage_id: 2,
  person_name: 'Ana Lima',
  corporation_name: 'Acme SA',
  owner_name: 'Bia',
  created_at: '2026-12-10T12:00:00Z'
}

function activity(id: number, overrides: Record<string, unknown> = {}) {
  return {
    id,
    type: { id: 1, name: 'Ligação', icon: 'phone' },
    subject: `Atividade ${id}`,
    due_date: '2026-12-01',
    due_time: null,
    priority: '',
    owner_name: 'Bia',
    done: false,
    ...overrides
  }
}

let ACTIVITIES: ReturnType<typeof activity>[] = []

function mockApi(patch = vi.fn((_url: string, opts: { body: { stage_id: number } }) => ({ ...DEAL, stage_id: opts.body.stage_id }))) {
  request.mockImplementation((url: string, opts?: { method?: string, body: { stage_id: number } }) => {
    if (url.startsWith('/companies/c1/activities/') && opts?.method === 'PATCH') return {}
    if (opts?.method === 'PATCH') return patch(url, opts)
    if (url === '/companies/c1/activities') return { count: ACTIVITIES.length, next: null, previous: null, results: ACTIVITIES }
    if (url === '/companies/c1/deals/5') return DEAL
    if (url === '/companies/c1/pipelines/7') return PIPELINE
    throw new Error(`unexpected ${url}`)
  })
  return patch
}

async function mountDeal() {
  const wrapper = await mountSuspended(DealPage)
  await flushPromises()
  return wrapper
}

function stageButtons(wrapper: Awaited<ReturnType<typeof mountSuspended>>) {
  return wrapper.find('[data-testid="stage-bar"]').findAll('button')
}

describe('deal page', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    clearNuxtData()
    ACTIVITIES = []
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  it('shows the deal details and its pipeline stages, marking the current one', async () => {
    mockApi()

    const wrapper = await mountDeal()

    const text = wrapper.text()
    for (const part of ['Vendas', 'R$ 15.000,00', 'Aberto', 'Acme SA', 'Ana Lima', 'Bia', '10/12/2026']) {
      expect(text).toContain(part)
    }
    const buttons = stageButtons(wrapper)
    expect(buttons.map(b => b.text())).toEqual(['Qualificação', 'Proposta', 'Fechamento'])
    expect(buttons.map(b => b.attributes('aria-current'))).toEqual([undefined, 'step', undefined])
  })

  it('moves the deal when a stage is clicked', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[2]!.trigger('click')
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { stage_id: 3 } })
    expect(stageButtons(wrapper)[2]!.attributes('aria-current')).toBe('step')
  })

  it('ignores a click on the current stage', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[1]!.trigger('click')

    expect(patch).not.toHaveBeenCalled()
  })

  it('keeps the stage and warns when saving fails', async () => {
    mockApi(vi.fn().mockRejectedValue(new Error('boom')))
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[0]!.trigger('click')
    await flushPromises()

    expect(stageButtons(wrapper)[1]!.attributes('aria-current')).toBe('step')
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível mover o negócio', color: 'error' }))
  })
})

describe('deal page activities', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    clearNuxtData()
    ACTIVITIES = []
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  it('loads the deal activities, split into pending and completed', async () => {
    ACTIVITIES = [
      activity(1, { subject: 'Ligar', priority: 'high' }),
      activity(2, { subject: 'Enviar proposta', done: true })
    ]
    mockApi()

    const wrapper = await mountDeal()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query: { deal_id: '5', page_size: 100 } })
    const section = wrapper.find('[data-testid="activities"]')
    expect(section.findAll('h3').map(h => h.text())).toEqual(['Pendentes', 'Concluídas'])
    const rows = section.findAll('[data-testid="activity-row"]')
    expect(rows.map(r => r.text())).toEqual([expect.stringContaining('Ligar'), expect.stringContaining('Enviar proposta')])
    expect(rows[0]!.text()).toContain('Alta')
    // 2026-12-01 is in the past: the pending one is overdue (red), the completed one is muted.
    expect(rows[0]!.find('[data-testid="activity-due"]').classes()).toContain('text-error')
    expect(rows[1]!.find('[data-testid="activity-due"]').classes()).toContain('text-muted')
  })

  it('says when there is no activity', async () => {
    mockApi()

    const wrapper = await mountDeal()

    expect(wrapper.find('[data-testid="activities"]').text()).toContain('Nenhuma atividade ainda.')
  })

  it('completes an activity from its checkbox and reloads the list', async () => {
    ACTIVITIES = [activity(1)]
    mockApi()
    const wrapper = await mountDeal()

    ACTIVITIES = [activity(1, { done: true })]
    await wrapper.find('[data-testid="activity-done"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities/1', { method: 'PATCH', body: { done: true } })
    expect(wrapper.find('[data-testid="activities"] h3').text()).toBe('Concluídas')
  })

  it('warns when completing fails', async () => {
    ACTIVITIES = [activity(1)]
    mockApi()
    const wrapper = await mountDeal()
    request.mockRejectedValueOnce(new Error('boom'))

    await wrapper.find('[data-testid="activity-done"]').trigger('click')
    await flushPromises()

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível atualizar a atividade', color: 'error' }))
  })
})
