import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { formatMoney } from '~/utils/format'
import UDropdownMenu from '@nuxt/ui/components/DropdownMenu.vue'
import DealPage from '~/pages/deals/[id].vue'

const { request, toastAdd, route, navigate } = vi.hoisted(() => ({
  request: vi.fn(),
  toastAdd: vi.fn(),
  route: { params: { id: '5' }, query: {} as Record<string, string> },
  navigate: vi.fn()
}))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useRoute', () => () => route)
mockNuxtImport('navigateTo', () => navigate)
// A page left mounted would refetch, with the next test's mocks, when the company changes.
enableAutoUnmount(afterEach)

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
  lost_reason: '',
  lost_reason_detail: '',
  lost_note: '',
  person_id: 3,
  person_name: 'Ana Lima',
  corporation_id: 4,
  corporation_name: 'Acme SA',
  owner_id: 2,
  owner_name: 'Bia',
  tags: [{ id: 1, name: 'Quente', color: '#ef4444' }],
  closed_at: null,
  created_at: '2026-12-10T12:00:00Z',
  custom_fields: {}
}

function activity(id: number, overrides: Record<string, unknown> = {}) {
  return {
    id,
    type: { id: 1, name: 'Ligação', icon: 'phone' },
    subject: `Atividade ${id}`,
    due_date: '2026-12-01',
    due_time: null,
    priority: '',
    duration: null,
    location: '',
    participants: [] as { id: number, name: string }[],
    note: '',
    owner_name: 'Bia',
    done: false,
    ...overrides
  }
}

let ACTIVITIES: ReturnType<typeof activity>[] = []
let STAGE_HISTORY: { stage_id: number, entered_at: string }[] = []

const field = (id: number, entity: string, key: string, name: string, extra: Record<string, unknown> = {}) =>
  ({ id, entity, key, name, field_type: 'text', position: id, options: [], group_id: null, is_important: false, is_required: false, all_stages: true, stage_ids: [], ...extra })
const standardRules = (important: string[] = []) =>
  ['value', 'person', 'corporation', 'owner', 'tags'].map(key => ({ key, is_important: important.includes(key), is_required: false, all_stages: true, stage_ids: [] }))
let FIELDS: ReturnType<typeof field>[] = []
let STANDARD = standardRules()
let GROUPS: Record<string, unknown>[] = []
const PERSON = {
  id: 3,
  name: 'Ana Lima',
  cpf: '12345678909',
  owner_id: 2,
  owner_name: 'Bia',
  corporation_id: 4,
  corporation_name: 'Acme SA',
  tags: [],
  phones: [{ number: '+5511987654321', type: 'mobile', is_primary: true }],
  emails: [{ email: 'ana@acme.com', type: 'work', is_primary: true }]
}
const CORPORATION = {
  id: 4,
  name: 'Acme SA',
  cnpj: '11222333000181',
  website: 'acme.com.br',
  segment: 'Indústria',
  zip_code: '01310100',
  street: 'Av. Paulista',
  number: '1000',
  complement: '',
  neighborhood: 'Bela Vista',
  city: 'São Paulo',
  state: 'SP',
  owner_id: 2,
  owner_name: 'Bia',
  tags: [],
  phones: [],
  emails: []
}
const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

function mockApi(
  patch = vi.fn((_url: string, opts: { body: Record<string, unknown> }) => ({ ...DEAL, ...opts.body })),
  deal: Record<string, unknown> = DEAL
) {
  request.mockImplementation((url: string, opts?: { method?: string, body: Record<string, unknown>, query?: Record<string, unknown> }) => {
    if (url.startsWith('/companies/c1/activities/') && opts?.method === 'PATCH') return {}
    if (opts?.method === 'PATCH') return patch(url, opts)
    if (url === '/companies/c1/activities') return activitiesPage(opts!.query!)
    if (url === '/companies/c1/deals/5') return deal
    if (url === '/companies/c1/deals/5/stage-history') return STAGE_HISTORY
    if (url === '/companies/c1/pipelines/7') return PIPELINE
    if (url === '/companies/c1/custom-fields') return page(FIELDS.filter(f => f.entity === opts!.query!.entity))
    if (url === '/companies/c1/custom-field-groups') return page(GROUPS.filter(g => g.entity === opts!.query!.entity))
    if (url === '/companies/c1/custom-fields/standard') return STANDARD
    if (url === '/companies/c1/people/3') return PERSON
    if (url === '/companies/c1/corporations/4') return CORPORATION
    if (url === '/companies/c1/members') return { count: 1, next: null, previous: null, results: [{ user_id: 2, email: 'bia@acme.com', name: 'Bia' }] }
    throw new Error(`unexpected ${url}`)
  })
  return patch
}

// Mimics the API's done/pinned filters, '-due' ordering and paging.
function activitiesPage(query: Record<string, unknown>) {
  let rows = ACTIVITIES.filter(a => (query.done === undefined || a.done === query.done) && (!query.pinned || a.pinned_at))
  if (query.ordering === '-due') rows = [...rows].sort((a, b) => b.due_date.localeCompare(a.due_date))
  const size = query.page_size as number
  const page = (query.page as number | undefined) ?? 1
  return { count: rows.length, next: page * size < rows.length ? 'more' : null, previous: null, results: rows.slice((page - 1) * size, page * size) }
}

async function mountDeal() {
  const wrapper = await mountSuspended(DealPage, { global: { stubs: { DealLostModal: true, DealPipelineModal: true, DealRequiredFieldsModal: true } } })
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
    STAGE_HISTORY = []
    FIELDS = []
    GROUPS = []
    STANDARD = standardRules()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  it('shows the deal details', async () => {
    mockApi()

    const wrapper = await mountDeal()

    const text = wrapper.text()
    for (const part of ['Vendas · Proposta', 'R$ 15.000,00', 'Aberto', 'Bia', '10/12/2026', 'Quente']) {
      expect(text).toContain(part)
    }
    expect(text).not.toContain('Motivo da perda')
    const links = wrapper.find('[data-testid="deal-details"]').findAll('a')
    expect(links.map(a => [a.text(), a.attributes('href')])).toEqual([['Ana Lima', '/people/3'], ['Acme SA', '/corporations/4']])
    expect(wrapper.find('[data-testid="edit-deal"]').exists()).toBe(false)
  })

  it('shows why a lost deal was lost', async () => {
    mockApi(undefined, { ...DEAL, status: 'lost', lost_reason: 'Preço' })

    const wrapper = await mountDeal()

    expect(wrapper.find('[data-testid="deal-details"]').text()).toContain('Motivo da perdaPreço')
  })

  it('renames the deal by clicking its title; Esc, blank or unchanged saves nothing', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()
    const edit = async () => {
      await wrapper.find('[data-testid="deal-name"]').trigger('click')
      return wrapper.find('input[aria-label="Título do negócio"]')
    }

    let input = await edit()
    await input.setValue('  ')
    await input.trigger('keydown', { key: 'Enter' })
    input = await edit()
    await input.setValue('Outro nome')
    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('input[aria-label="Título do negócio"]').exists()).toBe(false)
    expect(patch).not.toHaveBeenCalled()

    input = await edit()
    expect((input.element as HTMLInputElement).value).toBe(DEAL.name)
    await input.setValue('Wagner Vinicius - renovação')
    await input.trigger('keydown', { key: 'Enter' })
    await input.trigger('blur')
    await flushPromises()

    expect(patch).toHaveBeenCalledTimes(1)
    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { name: 'Wagner Vinicius - renovação' } })
  })

  it('marks the current stage', async () => {
    mockApi()
    const wrapper = await mountDeal()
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
    expect(wrapper.find('[data-testid="deal-details"]').text()).toContain('Vendas · Fechamento')
  })

  it('asks for the required fields when a move needs them, then reloads once moved', async () => {
    const detail = 'Fill in the required fields for this stage: Valor'
    mockApi(vi.fn().mockRejectedValue({ status: 422, data: { detail } }))
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[2]!.trigger('click')
    await flushPromises()

    const modal = wrapper.findComponent({ name: 'DealRequiredFieldsModal' })
    expect(modal.props()).toMatchObject({ dealId: 5, stageId: 3, open: true })
    expect(modal.props('pipelineId')).toBeUndefined()
    expect(toastAdd).not.toHaveBeenCalled()

    request.mockClear()
    modal.vm.$emit('moved', {})
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/deals/5')
    expect(request).toHaveBeenCalledWith('/companies/c1/deals/5/stage-history')
  })

  it('passes the target pipeline to the required fields window', async () => {
    const detail = 'Fill in the required fields for this stage: Valor'
    mockApi(vi.fn().mockRejectedValue({ status: 422, data: { detail } }))
    const wrapper = await mountDeal()

    wrapper.findComponent({ name: 'DealPipelineModal' }).vm.$emit('move', { pipeline: { id: 8, name: 'Pós-venda', stages: [] }, stage_id: 11 })
    await flushPromises()

    expect(wrapper.findComponent({ name: 'DealRequiredFieldsModal' }).props()).toMatchObject({ dealId: 5, stageId: 11, pipelineId: 8, open: true })
  })

  it('shows the days spent in each stage the deal went through', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-15T12:00:00Z'))
    STAGE_HISTORY = [
      { stage_id: 1, entered_at: '2026-12-10T12:00:00Z' },
      { stage_id: 2, entered_at: '2026-12-13T12:00:00Z' }
    ]
    mockApi()

    const wrapper = await mountDeal()

    expect(stageButtons(wrapper).map(b => b.text())).toEqual(['3d · Qualificação', '2d · Proposta', 'Fechamento'])
    vi.useRealTimers()
  })

  it('stops counting the stage days when the deal was closed', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-15T12:00:00Z'))
    STAGE_HISTORY = [{ stage_id: 2, entered_at: '2026-12-10T12:00:00Z' }]
    mockApi(undefined, { ...DEAL, status: 'won', closed_at: '2026-12-11T12:00:00Z' })

    const wrapper = await mountDeal()

    expect(stageButtons(wrapper)[1]!.text()).toBe('1d · Proposta')
    vi.useRealTimers()
  })

  it('reloads the stage days after moving', async () => {
    mockApi()
    const wrapper = await mountDeal()
    STAGE_HISTORY = [{ stage_id: 3, entered_at: new Date().toISOString() }]

    await stageButtons(wrapper)[2]!.trigger('click')
    await flushPromises()

    expect(stageButtons(wrapper)[2]!.text()).toBe('0d · Fechamento')
  })

  it('moves the deal to another pipeline from the modal under the stages', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()
    const modal = () => wrapper.findComponent({ name: 'DealPipelineModal' })
    const label = wrapper.find('[data-testid="change-pipeline"]')
    expect(label.text()).toBe('Vendas → Proposta')

    await label.trigger('click')
    expect(modal().props()).toMatchObject({ open: true, pipelineId: 7, stageId: 2 })
    const postSale = { id: 8, name: 'Pós-venda', stages: [{ id: 10, name: 'Onboarding', position: 0 }, { id: 11, name: 'Ativo', position: 1 }] }
    modal().vm.$emit('move', { pipeline: postSale, stage_id: 11 })
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { pipeline_id: 8, stage_id: 11 } })
    expect(stageButtons(wrapper).map(b => b.text())).toEqual(['Onboarding', 'Ativo'])
    expect(stageButtons(wrapper)[1]!.attributes('aria-current')).toBe('step')
    expect(wrapper.find('[data-testid="change-pipeline"]').text()).toBe('Pós-venda → Ativo')
  })

  it('keeps the pipeline when moving to another one fails', async () => {
    mockApi(vi.fn().mockRejectedValue(new Error('boom')))
    const wrapper = await mountDeal()

    wrapper.findComponent({ name: 'DealPipelineModal' }).vm.$emit('move', { pipeline: { id: 8, name: 'Pós-venda', stages: [] }, stage_id: 11 })
    await flushPromises()

    expect(wrapper.find('[data-testid="change-pipeline"]').text()).toBe('Vendas → Proposta')
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível mover o negócio', color: 'error' }))
  })

  it('ignores a click on the current stage', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[1]!.trigger('click')

    expect(patch).not.toHaveBeenCalled()
  })

  it('edits the standard fields in the Negócio section, and reloads after saving', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()
    const section = wrapper.find('[data-testid="deal-details"]')

    await section.find('[data-testid="field-edit-one"]').trigger('click')
    await section.find('input').setValue('2.000,50')
    request.mockClear()
    await section.find('[data-testid="field-save-one"]').trigger('click')
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { value: '2000.50' } })
    expect(request).toHaveBeenCalledWith('/companies/c1/deals/5')
  })

  it('opens the Valor editor when linked with ?edit=value, then drops the query', async () => {
    mockApi()
    route.query = { edit: 'value' }
    try {
      const wrapper = await mountDeal()

      expect(wrapper.find('[data-testid="deal-details"] [data-testid="field-save-one"]').exists()).toBe(true)
      expect(wrapper.find('[data-testid="deal-details"] input[aria-label="Valor"]').exists()).toBe(true)
      expect(navigate).toHaveBeenCalledWith({ query: {} }, { replace: true })
    }
    finally {
      route.query = {}
    }
  })

  it('changes the owner from the header', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()

    wrapper.findComponent({ name: 'MemberSelect' }).vm.$emit('update:modelValue', 9)
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { owner_id: 9 } })
  })

  it('marks the deal as won, then reopens it', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()
    expect(wrapper.find('[data-testid="deal-reopen"]').exists()).toBe(false)

    await wrapper.find('[data-testid="deal-won"]').trigger('click')
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { status: 'won' } })
    expect(wrapper.find('[data-testid="deal-status"]').text()).toBe('Ganho')
    expect(wrapper.find('[data-testid="deal-won"]').exists()).toBe(false)

    await wrapper.find('[data-testid="deal-reopen"]').trigger('click')
    await flushPromises()

    expect(patch).toHaveBeenLastCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { status: 'open' } })
    expect(wrapper.find('[data-testid="deal-won"]').exists()).toBe(true)
  })

  it('marks the deal as lost with the reason and note from the modal', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()
    const modal = () => wrapper.findComponent({ name: 'DealLostModal' })

    await wrapper.find('[data-testid="deal-lost"]').trigger('click')
    expect(modal().props('open')).toBe(true)
    modal().vm.$emit('confirm', { lost_reason: 'Preço', lost_note: 'Achou caro' })
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', {
      method: 'PATCH',
      body: { status: 'lost', lost_reason: 'Preço', lost_note: 'Achou caro' }
    })
    expect(wrapper.find('[data-testid="deal-status"]').text()).toBe('Perdido')
    const details = wrapper.find('[data-testid="deal-details"]').text()
    expect(details).toContain('Motivo da perdaPreço')
    expect(details).toContain('Observação da perdaAchou caro')
  })

  it('warns when the status change fails', async () => {
    mockApi(vi.fn().mockRejectedValue(new Error('boom')))
    const wrapper = await mountDeal()

    await wrapper.find('[data-testid="deal-won"]').trigger('click')
    await flushPromises()

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível marcar como ganho', color: 'error' }))
    expect(wrapper.find('[data-testid="deal-won"]').exists()).toBe(true)
  })

  it('keeps the stage and warns when saving fails', async () => {
    mockApi(vi.fn().mockRejectedValue(new Error('boom')))
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[0]!.trigger('click')
    await flushPromises()

    expect(stageButtons(wrapper)[1]!.attributes('aria-current')).toBe('step')
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível mover o negócio', color: 'error' }))
  })

  describe('custom fields', () => {
    const sectionTitles = (wrapper: Awaited<ReturnType<typeof mountDeal>>) =>
      wrapper.find('[data-testid="deal-card"]').findAll('h3').map(h => h.text().replace(/\s+/g, ' '))

    const highlight = (wrapper: Awaited<ReturnType<typeof mountDeal>>) => wrapper.find('[data-testid="highlight"]')
    const rowTexts = (wrapper: Awaited<ReturnType<typeof mountDeal>>) => highlight(wrapper).findAll('[data-testid="field-row"]').map(r => r.text())
    const requiredStandard = (required: string[], stageIds: number[], important: string[] = []) =>
      standardRules(important).map(r => (required.includes(r.key) ? { ...r, is_required: true, all_stages: false, stage_ids: stageIds } : r))

    it('opens the deal card with Destaque: important fields, empty ones too, also kept below', async () => {
      STANDARD = standardRules(['value', 'person', 'tags'])
      FIELDS = [field(1, 'deal', 'origin', 'Origem', { is_important: true }), field(2, 'deal', 'note', 'Nota', { is_important: true })]
      mockApi(undefined, { ...DEAL, custom_fields: { origin: 'Indicação' } })

      const wrapper = await mountDeal()

      expect(sectionTitles(wrapper)[0]).toBe('Destaque')
      expect(rowTexts(wrapper)).toEqual([`Valor${formatMoney('15000.00')}`, 'PessoaAna Lima', 'EtiquetasQuente', 'OrigemIndicação', 'Nota—'])
      expect(highlight(wrapper).find('[data-testid="fields-toggle-empty"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="deal-details"]').text()).toContain(formatMoney('15000.00'))
      expect(wrapper.find('[data-testid="deal-card"]').text().match(/Indicação/g)).toHaveLength(2)
      expect(wrapper.find('[data-testid="important-fields"]').exists()).toBe(false)
    })

    it('adds the fields required to enter the next stage, marked, without repeating the important ones', async () => {
      STANDARD = requiredStandard(['owner', 'value'], [3], ['value'])
      FIELDS = [
        field(1, 'deal', 'origin', 'Origem', { is_important: true }),
        field(2, 'deal', 'budget', 'Orçamento', { is_required: true, all_stages: false, stage_ids: [3] }),
        field(3, 'deal', 'later', 'Só no fechamento', { is_required: true, all_stages: false, stage_ids: [3] }),
        field(4, 'deal', 'other', 'Outra etapa', { is_required: true, all_stages: false, stage_ids: [1] })
      ]
      mockApi(undefined, { ...DEAL, value: '0.00', owner_id: null, owner_name: null, custom_fields: { budget: 'x' } })

      const wrapper = await mountDeal()

      expect(rowTexts(wrapper)).toEqual([`Valor *${formatMoney('0.00')}`, 'Responsável *', 'Origem—', 'Orçamento *x', 'Só no fechamento *—'])
      const mark = highlight(wrapper).find('[data-testid="required-mark"]')
      expect(mark.attributes('title')).toBe('Obrigatório para entrar em Fechamento')
      expect(highlight(wrapper).findAll('[data-testid="required-mark"]')).toHaveLength(4)
    })

    it('shows nothing from the next stage when the deal is in the last one', async () => {
      STANDARD = requiredStandard(['owner'], [3], ['tags'])
      FIELDS = [field(1, 'deal', 'budget', 'Orçamento', { is_required: true, all_stages: false, stage_ids: [3] })]
      mockApi(undefined, { ...DEAL, stage_id: 3 })

      const wrapper = await mountDeal()

      expect(rowTexts(wrapper)).toEqual(['EtiquetasQuente'])
    })

    it('has no Destaque when nothing is important or required next', async () => {
      FIELDS = [field(1, 'deal', 'origin', 'Origem')]
      mockApi()

      const wrapper = await mountDeal()

      expect(highlight(wrapper).exists()).toBe(false)
    })

    it('edits a Destaque row in place and reloads', async () => {
      FIELDS = [field(1, 'deal', 'origin', 'Origem', { is_important: true })]
      const patch = mockApi()
      const wrapper = await mountDeal()
      const section = highlight(wrapper)

      await section.find('[data-testid="field-edit-one"]').trigger('click')
      await section.find('input').setValue('Indicação')
      request.mockClear()
      await section.find('[data-testid="field-save-one"]').trigger('click')
      await flushPromises()

      expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { custom_fields: { origin: 'Indicação' } } })
      expect(request).toHaveBeenCalledWith('/companies/c1/deals/5')
    })

    it('shows a custom deal field only in its stages', async () => {
      FIELDS = [
        field(1, 'deal', 'everywhere', 'Em todas'),
        field(2, 'deal', 'here', 'Nesta etapa', { all_stages: false, stage_ids: [2], is_important: true }),
        field(3, 'deal', 'there', 'Outra etapa', { all_stages: false, stage_ids: [3], is_important: true })
      ]
      mockApi(undefined, { ...DEAL, custom_fields: { everywhere: 'a', here: 'b', there: 'c' } })

      const wrapper = await mountDeal()

      const text = wrapper.find('[data-testid="deal-card"]').text()
      expect(text).toContain('Em todas')
      expect(text).toContain('Nesta etapa')
      expect(text).not.toContain('Outra etapa')
      expect(highlight(wrapper).text()).not.toContain('Outra etapa')
    })

    it('updates the fields shown when the stage changes', async () => {
      FIELDS = [field(1, 'deal', 'there', 'Outra etapa', { all_stages: false, stage_ids: [3] })]
      const deal = { ...DEAL, custom_fields: { there: 'c' } }
      mockApi(vi.fn((_url: string, opts: { body: Record<string, unknown> }) => ({ ...deal, ...opts.body })), deal)
      const wrapper = await mountDeal()
      expect(sectionTitles(wrapper)).toEqual(['Negócio', 'Detalhes', 'Pessoa', 'Empresa'])
      expect(wrapper.find('[data-testid="deal-card"]').text()).not.toContain('Outra etapa')

      await stageButtons(wrapper)[2]!.trigger('click')
      await flushPromises()

      expect(wrapper.find('[data-testid="deal-card"]').text()).toContain('Outra etapa')
    })

    it('says there are no custom fields and links to manage them', async () => {
      mockApi()

      const wrapper = await mountDeal()

      expect(sectionTitles(wrapper)).toEqual(['Negócio', 'Detalhes', 'Pessoa', 'Empresa'])
      const none = wrapper.find('[data-testid="fields-none"]')
      expect(none.text()).toContain('Nenhum campo personalizado.')
      expect(none.find('a').attributes('href')).toBe('/settings/fields')
    })

    it('has a section per field group of this stage, in order, after Detalhes', async () => {
      FIELDS = [
        field(1, 'deal', 'a', 'Solta'),
        field(2, 'deal', 'b', 'Do segundo', { group_id: 2 }),
        field(3, 'deal', 'c', 'Do primeiro', { group_id: 1 }),
        field(4, 'deal', 'd', 'Só na etapa 3', { group_id: 3, all_stages: false, stage_ids: [3] })
      ]
      GROUPS = [
        { id: 2, entity: 'deal', name: 'Segundo', position: 1 },
        { id: 1, entity: 'deal', name: 'Primeiro', position: 0 },
        { id: 3, entity: 'deal', name: 'Terceiro', position: 2 }
      ]
      mockApi(undefined, { ...DEAL, custom_fields: { a: 'x', c: 'y' } })

      const wrapper = await mountDeal()

      expect(sectionTitles(wrapper)).toEqual(['Negócio', 'Detalhes', 'Primeiro1/1', 'Segundo0/1', 'Pessoa', 'Empresa'])
    })

    it('shows the linked person and corporation data, not their custom fields', async () => {
      FIELDS = [field(1, 'person', 'role', 'Cargo'), field(2, 'corporation', 'size', 'Porte')]
      mockApi()

      const wrapper = await mountDeal()

      const person = wrapper.find('[data-testid="deal-person"]').text()
      for (const part of ['Ana Lima', '123.456.789-09', '(11) 98765-4321', 'ana@acme.com', 'Acme SA', 'Bia']) expect(person).toContain(part)
      const corporation = wrapper.find('[data-testid="deal-corporation"]').text()
      for (const part of ['11.222.333/0001-81', 'acme.com.br', 'Indústria', 'Av. Paulista, 1000', '01310-100']) expect(corporation).toContain(part)
      expect(wrapper.text()).not.toContain('Cargo')
      expect(wrapper.text()).not.toContain('Porte')
      expect(request).not.toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'person', page_size: 100 } })
      expect(request).not.toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'corporation', page_size: 100 } })
    })

    it('has no Pessoa or Empresa section without them on the deal', async () => {
      mockApi(undefined, { ...DEAL, person_id: null, person_name: null, corporation_id: null, corporation_name: null })

      const wrapper = await mountDeal()

      expect(sectionTitles(wrapper)).toEqual(['Negócio', 'Detalhes'])
      expect(request).not.toHaveBeenCalledWith(expect.stringContaining('/people/'), expect.anything())
      expect(request).not.toHaveBeenCalledWith(expect.stringContaining('/corporations/'), expect.anything())
    })

    it('saves a section and refetches the deal', async () => {
      const patch = mockApi()
      const wrapper = await mountDeal()
      const dealGets = () => request.mock.calls.filter(c => c[0] === '/companies/c1/deals/5' && !c[1]).length
      const before = dealGets()
      const row = wrapper.findAll('[data-testid="deal-person"] [data-testid="field-row"]').find(r => r.find('dt').text() === 'CPF')!

      await row.find('[data-testid="field-edit-one"]').trigger('click')
      await row.find('input').setValue('52998224725')
      await wrapper.find('[data-testid="deal-person"] [data-testid="field-save-one"]').trigger('click')
      await flushPromises()

      expect(patch).toHaveBeenCalledWith('/companies/c1/people/3', expect.objectContaining({ body: { cpf: '52998224725' } }))
      expect(dealGets()).toBe(before + 1)
    })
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

  it('lists the open activities, then the history latest first', async () => {
    ACTIVITIES = [
      activity(1, { subject: 'Demo', done: true, due_date: '2026-11-01' }),
      activity(2, { subject: 'Ligar', priority: 'high' }),
      activity(3, { subject: 'Proposta', done: true, due_date: '2026-11-20' })
    ]
    mockApi()

    const wrapper = await mountDeal()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query: { deal_id: '5', done: false, page_size: 100 } })
    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query: { deal_id: '5', pinned: true, page_size: 100 } })
    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query: { deal_id: '5', done: true, ordering: '-due', page_size: 20 } })
    const subjects = (testid: string) => wrapper.find(`[data-testid="${testid}"]`).findAll('[data-testid="activity-open"]').map(b => b.text())
    expect(subjects('open-activities')).toEqual(['Ligar'])
    expect(subjects('history')).toEqual(['Proposta', 'Demo'])
    const toggles = wrapper.findAll('[data-testid="section-toggle"]').map(t => t.text().replace(/\s+/g, ' '))
    expect(toggles).toEqual(['Atividades 1', 'Histórico 2'])
    const row = wrapper.find('[data-testid="open-activities"] [data-testid="activity-row"]')
    expect(row.text()).toContain('Alta')
    // 2026-12-01 is in the past: the open one is overdue (red), the done ones are muted.
    expect(row.find('[data-testid="activity-due"]').classes()).toContain('text-error')
    expect(wrapper.find('[data-testid="history"] [data-testid="activity-due"]').classes()).toContain('text-muted')
  })

  it('folds a section from its title', async () => {
    ACTIVITIES = [activity(1, { subject: 'Ligar' })]
    mockApi()
    const wrapper = await mountDeal()
    const toggle = wrapper.find('[data-testid="open-activities"] [data-testid="section-toggle"]')

    await toggle.trigger('click')

    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('[data-testid="open-activities"] > div').attributes('style')).toContain('display: none')
    expect(wrapper.find('[data-testid="history"] [data-testid="section-toggle"]').attributes('aria-expanded')).toBe('true')
  })

  it('shows every card\'s details while "Expandir tudo" is on', async () => {
    ACTIVITIES = [
      activity(1, { duration: 30, location: 'Sala 2', participants: [{ id: 9, name: 'Caio' }], note: 'Levar contrato' }),
      activity(2, { done: true, note: 'Feito' }),
      activity(3)
    ]
    mockApi()
    const wrapper = await mountDeal()
    expect(wrapper.findAll('[data-testid="activity-details"]')).toHaveLength(0)

    await wrapper.find('button[data-testid="expand-all"], [data-testid="expand-all"] button').trigger('click')

    const details = wrapper.findAll('[data-testid="activity-details"]').map(d => d.text())
    expect(details).toEqual([
      expect.stringMatching(/Duração30 min.*LocalSala 2.*ParticipantesCaio.*NotaLevar contrato/),
      'NotaFeito'
    ])
  })

  it('puts the pinned activities in the focus, latest pinned first, and keeps them in their list', async () => {
    ACTIVITIES = [
      activity(1, { subject: 'Ligar', pinned_at: '2026-12-10T10:00:00Z' }),
      activity(2, { subject: 'Proposta', done: true, pinned_at: '2026-12-12T10:00:00Z' }),
      activity(3, { subject: 'Reunião' })
    ]
    mockApi()

    const wrapper = await mountDeal()

    const subjects = (testid: string) => wrapper.find(`[data-testid="${testid}"]`).findAll('[data-testid="activity-open"]').map(b => b.text())
    expect(subjects('focus')).toEqual(['Proposta', 'Ligar'])
    expect(subjects('open-activities')).toEqual(['Ligar', 'Reunião'])
    expect(subjects('history')).toEqual(['Proposta'])
    const pins = wrapper.find('[data-testid="open-activities"]').findAll('[data-testid="activity-pin"]')
    expect(pins.map(b => b.attributes('aria-label'))).toEqual(['Desafixar do foco', 'Fixar no foco'])
  })

  it('pins and unpins from the card, then reloads', async () => {
    ACTIVITIES = [activity(1)]
    mockApi()
    const wrapper = await mountDeal()
    expect(wrapper.find('[data-testid="focus"]').exists()).toBe(false)

    ACTIVITIES = [activity(1, { pinned_at: '2026-12-12T10:00:00Z' })]
    await wrapper.find('[data-testid="activity-pin"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities/1', { method: 'PATCH', body: { pinned: true } })
    expect(wrapper.find('[data-testid="focus"]').exists()).toBe(true)

    ACTIVITIES = [activity(1)]
    await wrapper.find('[data-testid="focus"] [data-testid="activity-pin"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities/1', { method: 'PATCH', body: { pinned: false } })
    expect(wrapper.find('[data-testid="focus"]').exists()).toBe(false)
  })

  it('warns when pinning fails', async () => {
    ACTIVITIES = [activity(1)]
    mockApi()
    const wrapper = await mountDeal()
    request.mockRejectedValueOnce(new Error('boom'))

    await wrapper.find('[data-testid="activity-pin"]').trigger('click')
    await flushPromises()

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível fixar a atividade', color: 'error' }))
  })

  it('says when there is no activity', async () => {
    mockApi()

    const wrapper = await mountDeal()

    const text = wrapper.find('[data-testid="activities"]').text()
    expect(text).toContain('Nenhuma atividade aberta.')
    expect(text).toContain('Nada no histórico ainda.')
  })

  it('completes an activity from its checkbox and reloads the list', async () => {
    ACTIVITIES = [activity(1)]
    mockApi()
    const wrapper = await mountDeal()

    ACTIVITIES = [activity(1, { done: true })]
    await wrapper.find('[data-testid="activity-done"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities/1', { method: 'PATCH', body: { done: true } })
    expect(wrapper.find('[data-testid="history"] [data-testid="activity-open"]').text()).toBe('Atividade 1')
  })

  it('loads the history 20 at a time', async () => {
    ACTIVITIES = Array.from({ length: 25 }, (_, i) => activity(i + 1, { done: true, due_date: `2026-10-${String(i + 1).padStart(2, '0')}` }))
    mockApi()
    const wrapper = await mountDeal()
    const rows = () => wrapper.find('[data-testid="history"]').findAll('[data-testid="activity-open"]')
    expect(rows()).toHaveLength(20)
    expect(rows()[0]!.text()).toBe('Atividade 25')
    expect(wrapper.find('[data-testid="history"] [data-testid="section-toggle"]').text()).toContain('25')

    await wrapper.find('[data-testid="history-more"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query: { deal_id: '5', done: true, ordering: '-due', page_size: 20, page: 2 } })
    expect(rows()).toHaveLength(25)
    expect(rows()[24]!.text()).toBe('Atividade 1')
    expect(wrapper.find('[data-testid="history-more"]').exists()).toBe(false)
  })

  it('warns when loading more history fails', async () => {
    ACTIVITIES = Array.from({ length: 21 }, (_, i) => activity(i + 1, { done: true }))
    mockApi()
    const wrapper = await mountDeal()
    request.mockRejectedValueOnce(new Error('boom'))

    await wrapper.find('[data-testid="history-more"]').trigger('click')
    await flushPromises()

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível carregar o histórico', color: 'error' }))
    expect(wrapper.find('[data-testid="history"]').findAll('[data-testid="activity-open"]')).toHaveLength(20)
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

describe('deal page layout (⋯ menu)', () => {
  const COMPANY = { id: 'c1', name: 'Acme', role: 'owner' as const }
  const titles = (wrapper: Awaited<ReturnType<typeof mountDeal>>) =>
    wrapper.find('[data-testid="deal-card"]').findAll('h3').map(h => h.text().replace(/\s+/g, ' '))
  const card = (wrapper: Awaited<ReturnType<typeof mountDeal>>) => wrapper.find('[data-testid="deal-card"]')
  type Item = { label: string, disabled?: boolean, to?: string, onSelect?: () => void }
  const menu = (wrapper: Awaited<ReturnType<typeof mountDeal>>, index: number) =>
    (wrapper.findAllComponents(UDropdownMenu)[index]!.props('items') as Item[][]).flat()

  // The company PATCH answers with the company, as the API does.
  function mockLayoutApi() {
    const patch = vi.fn((url: string, opts: { body: Record<string, unknown> }) =>
      url === '/companies/c1' ? { ...COMPANY, ...opts.body } : { ...DEAL, ...opts.body })
    mockApi(patch)
    return patch
  }

  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    clearNuxtData()
    ACTIVITIES = []
    STAGE_HISTORY = []
    FIELDS = []
    GROUPS = []
    STANDARD = standardRules()
    useCompany().company.value = { ...COMPANY }
  })

  it('shows ⋯ on every section but Destaque, for owners and admins only', async () => {
    STANDARD = standardRules(['owner'])
    mockLayoutApi()
    const wrapper = await mountDeal()

    expect(titles(wrapper)).toEqual(['Destaque', 'Negócio', 'Detalhes', 'Pessoa', 'Empresa'])
    expect(card(wrapper).findAll('[data-testid="section-menu"]')).toHaveLength(4)
    expect(wrapper.find('[data-testid="highlight"] [data-testid="section-menu"]').exists()).toBe(false)
    expect(menu(wrapper, 0).map(i => i.label)).toEqual(['Mover para cima', 'Mover para baixo', 'Organizar campos', 'Gerenciar campos'])
    expect(menu(wrapper, 0).find(i => i.label === 'Gerenciar campos')!.to).toBe('/settings/fields')
    wrapper.unmount()

    useCompany().company.value = { ...COMPANY, role: 'admin' }
    expect(card(await mountDeal()).findAll('[data-testid="section-menu"]')).toHaveLength(4)
  })

  it('has no ⋯ for members', async () => {
    useCompany().company.value = { ...COMPANY, role: 'member' }
    mockLayoutApi()

    const wrapper = await mountDeal()

    expect(wrapper.find('[data-testid="section-menu"]').exists()).toBe(false)
  })

  it('moves a section up or down and saves the whole order, disabled at the ends', async () => {
    const patch = mockLayoutApi()
    const wrapper = await mountDeal()
    expect(menu(wrapper, 0).slice(0, 2).map(i => i.disabled)).toEqual([true, false])
    expect(menu(wrapper, 3).slice(0, 2).map(i => i.disabled)).toEqual([false, true])

    menu(wrapper, 3).find(i => i.label === 'Mover para cima')!.onSelect!()
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1', {
      method: 'PATCH',
      body: { deal_sidebar: { sections: ['deal', 'details', 'corporation', 'person'], fields: {} } }
    })
    expect(titles(wrapper)).toEqual(['Negócio', 'Detalhes', 'Empresa', 'Pessoa'])

    menu(wrapper, 0).find(i => i.label === 'Mover para baixo')!.onSelect!()
    await flushPromises()
    expect(titles(wrapper)).toEqual(['Detalhes', 'Negócio', 'Empresa', 'Pessoa'])
  })

  it('does not reload the deal when the layout is saved', async () => {
    mockLayoutApi()
    const wrapper = await mountDeal()
    request.mockClear()

    menu(wrapper, 0).find(i => i.label === 'Mover para baixo')!.onSelect!()
    await flushPromises()

    expect(request).toHaveBeenCalledTimes(1)
  })

  it('toasts when saving the layout fails and keeps the order', async () => {
    mockLayoutApi()
    const wrapper = await mountDeal()
    request.mockRejectedValueOnce(new Error('boom'))

    menu(wrapper, 3).find(i => i.label === 'Mover para cima')!.onSelect!()
    await flushPromises()

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível salvar o layout', color: 'error' }))
    expect(titles(wrapper)).toEqual(['Negócio', 'Detalhes', 'Pessoa', 'Empresa'])
  })

  it('applies the stored section order; unlisted sections follow in default order and unknown keys are ignored', async () => {
    FIELDS = [field(1, 'deal', 'a', 'Solta'), field(2, 'deal', 'b', 'Do grupo', { group_id: 1 })]
    GROUPS = [{ id: 1, entity: 'deal', name: 'Grupo', position: 0 }]
    useCompany().company.value = { ...COMPANY, deal_sidebar: { sections: ['corporation', 'group:99', 'group:1', 'ghost'], fields: {} } }
    mockLayoutApi()

    const wrapper = await mountDeal()

    expect(titles(wrapper)).toEqual(['Empresa', 'Grupo0/1', 'Negócio', 'Detalhes', 'Pessoa'])
  })

  it('applies the stored field order and hides hidden fields, even with the empty fields filter', async () => {
    FIELDS = [field(1, 'deal', 'a', 'Primeiro campo'), field(2, 'deal', 'b', 'Segundo campo')]
    useCompany().company.value = {
      ...COMPANY,
      deal_sidebar: {
        sections: [],
        fields: {
          deal: { order: ['owner', 'ghost', 'value'], hidden: ['tags', 'created_at', 'status'] },
          person: { order: ['emails'], hidden: ['cpf'] },
          details: { order: ['b', 'a'], hidden: [] }
        }
      }
    }
    mockApi(undefined, { ...DEAL, custom_fields: { a: 'x', b: 'y' } })

    const wrapper = await mountDeal()
    const labels = (testid: string) => wrapper.find(`[data-testid="${testid}"]`).findAll('dt').map(dt => dt.text())

    expect(labels('deal-details')).toEqual(['Responsável', 'Valor', 'Pessoa', 'Empresa', 'Etapa'])
    expect(labels('deal-person').slice(0, 2)).toEqual(['E-mails', 'Nome'])
    expect(labels('deal-person')).not.toContain('CPF')
    const details = card(wrapper).findAll('section').find(s => s.text().startsWith('Detalhes'))!
    expect(details.findAll('dt').map(dt => dt.text())).toEqual(['Segundo campo', 'Primeiro campo'])

    for (const toggle of wrapper.findAll('[data-testid="fields-toggle-empty"]')) await toggle.trigger('click')
    expect(labels('deal-details')).not.toContain('Etiquetas')
    expect(labels('deal-details')).not.toContain('Criado em')
    expect(labels('deal-person')).not.toContain('CPF')
  })

  it('still shows a hidden important field in Destaque', async () => {
    STANDARD = standardRules(['owner'])
    useCompany().company.value = { ...COMPANY, deal_sidebar: { sections: [], fields: { deal: { order: [], hidden: ['owner'] } } } }
    mockLayoutApi()

    const wrapper = await mountDeal()

    expect(wrapper.find('[data-testid="highlight"]').text()).toContain('Responsável')
    expect(wrapper.find('[data-testid="deal-details"]').text()).not.toContain('Responsável')
  })

  it('opens the field organizer from the menu', async () => {
    mockLayoutApi()
    const wrapper = await mountDeal()

    menu(wrapper, 2).find(i => i.label === 'Organizar campos')!.onSelect!()
    await flushPromises()

    const modals = wrapper.findAllComponents({ name: 'DealSidebarFieldsModal' })
    expect(modals.map(m => m.props('open'))).toEqual([false, false, true, false])
    expect(modals[2]!.props('section')).toBe('person')
  })
})
