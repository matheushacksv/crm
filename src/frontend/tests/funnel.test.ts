import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import UApp from '@nuxt/ui/components/App.vue'
import { defineComponent, h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import USelect from '@nuxt/ui/components/Select.vue'
import UDropdownMenu from '@nuxt/ui/components/DropdownMenu.vue'
import IndexPage from '~/pages/index.vue'
import DealCreateModal from '~/components/DealCreateModal.vue'
import DealCardSettingsModal from '~/components/DealCardSettingsModal.vue'
import PipelineEditor from '~/components/PipelineEditor.vue'
import DealFilterModal from '~/components/DealFilterModal.vue'

enableAutoUnmount(afterEach)

const { request, toastAdd, realtime } = vi.hoisted(() => ({
  request: vi.fn(),
  toastAdd: vi.fn(),
  realtime: { push: (_event: { kind: string }) => {} }
}))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useRealtime', () => (onEvent: (event: { kind: string }) => void) => {
  realtime.push = onEvent
})

const ACME = { id: 'c1', name: 'Acme', role: 'owner' as const }

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

const PIPELINE = {
  id: 7,
  name: 'Vendas',
  stages: [{ id: 1, name: 'Qualificação', position: 0, rotting_days: null }, { id: 2, name: 'Proposta', position: 1, rotting_days: null }]
}

const OTHER_PIPELINE = { id: 8, name: 'Pós-venda', stages: [{ id: 3, name: 'Onboarding', position: 0, rotting_days: null }] }

function deal(id: number, stageId: number, extra = {}) {
  return {
    id,
    name: `Negócio ${id}`,
    value: '1500.00',
    stage_id: stageId,
    person_id: null,

    person_name: null,
    corporation_id: null,

    corporation_name: null,
    owner_name: null,
    tags: [],
    stage_changed_at: null,
    next_activity_date: null,
    next_activity_time: null,
    created_at: '2026-12-01T12:00:00Z',
    updated_at: '2026-12-01T12:00:00Z',
    last_activity_updated_at: null,
    status: 'open',
    ...extra
  }
}

const TAGS = [{ id: 5, name: 'Quente', color: '#ef4444' }, { id: 6, name: 'Indicação', color: '#808080' }]

/** Answers the funnel's GETs; PATCH succeeds unless `patch` is overridden. */
const MEMBERS = [{ user_id: 3, email: 'ana@acme.com', name: 'Ana' }, { user_id: 4, email: 'bia@acme.com', name: null }]
const SAVED = [{
  id: 9,
  name: 'Grandes contas',
  visibility: 'company',
  conditions: { all: [{ entity: 'deal', field: 'value', operator: 'gt', value: 10000 }], any: [] },
  owner_id: 3,
  owner_name: 'Ana'
}]

/** The `conditions` query the board sends for a filter. */
const OPEN = JSON.stringify({ all: [{ entity: 'deal', field: 'status', operator: 'is', value: 'open' }], any: [] })

/** Answers the funnel's GETs; PATCH and PUT succeed unless overridden. */
function mockApi({ deals = [deal(1, 1)], summary = [{ stage_id: 1, count: 1, total_value: '1500.00' }], patch = vi.fn(), pipelines = [PIPELINE, OTHER_PIPELINE], favorites = [] as string[], put = vi.fn() } = {}) {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method === 'PATCH') return patch(url, opts)
    if (opts?.method === 'PUT') return put(url, opts)
    if (url.endsWith('/members')) return page(MEMBERS)
    if (url.endsWith('/filters')) return page(SAVED)
    if (url.endsWith('/filters/favorites')) return { keys: favorites }
    if (url.endsWith('/pipelines')) return page(structuredClone(pipelines)) // fresh objects, like real JSON
    if (url.endsWith('/deals/summary')) return summary
    if (url.endsWith('/deals')) return page(deals)
    throw new Error(`unexpected ${url}`)
  })
  return patch
}

// UApp provides what the card tooltips need, as in the real app.
const Board = defineComponent(() => () => h(UApp, null, () => h(IndexPage)))

async function mountBoard(stubs = {}) {
  const wrapper = await mountSuspended(Board, { global: { stubs } })
  await flushPromises()
  return wrapper
}

async function drag(wrapper: Awaited<ReturnType<typeof mountSuspended>>, cardIndex: number, columnIndex: number) {
  await wrapper.findAll('[data-testid="deal-card"]')[cardIndex]!.trigger('dragstart')
  await wrapper.findAll('[data-testid="stage-column"]')[columnIndex]!.trigger('drop')
  await flushPromises()
}

function cardsIn(wrapper: Awaited<ReturnType<typeof mountSuspended>>, columnIndex: number) {
  return wrapper.findAll('[data-testid="stage-column"]')[columnIndex]!
    .findAll('[data-testid="deal-card"]').map(c => c.text())
}

describe('useCompany', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = null
  })

  it('picks the first company of the user', async () => {
    request.mockResolvedValue(page([ACME, { id: 'c2', name: 'Beta', role: 'member' }]))

    expect(await useCompany().loadCompany()).toEqual(ACME)
    expect(request).toHaveBeenCalledWith('/companies')
  })

  it('is null when the user belongs to no company', async () => {
    request.mockResolvedValue(page([]))

    expect(await useCompany().loadCompany()).toBeNull()
  })
})

describe('funnel page', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    clearNuxtData()
    useCompany().company.value = ACME
    useCookie('crm_pipeline').value = null
    useCookie('crm_deal_filter').value = null
    useCookie('crm_deal_sort').value = null
  })

  it('shows the open deals of the first pipeline, by stage, with a summary per column', async () => {
    mockApi({
      deals: [deal(1, 1, { corporation_name: 'Acme SA', person_name: 'Ana', owner_name: 'Bia' }), deal(2, 2)],
      summary: [{ stage_id: 1, count: 1, total_value: '1500.00' }, { stage_id: 2, count: 1, total_value: '0.00' }]
    })

    const wrapper = await mountBoard()

    expect(request).toHaveBeenCalledWith('/companies/c1/deals', { query: { pipeline_id: 7, conditions: OPEN, ordering: '-created_at', page_size: 100 } })
    expect(request).toHaveBeenCalledWith('/companies/c1/deals/summary', { query: { pipeline_id: 7, conditions: OPEN } })
    const columns = wrapper.findAll('[data-testid="stage-column"]')
    expect(columns.map(c => c.find('h2').text())).toEqual(['Qualificação', 'Proposta'])
    expect(columns[0]!.find('[data-testid="stage-summary"]').text()).toBe('1 negócio · R$ 1.500,00')
    expect(cardsIn(wrapper, 0)[0]).toContain('Negócio 1')
    expect(cardsIn(wrapper, 0)[0]).toContain('Acme SA · Ana')
    expect(cardsIn(wrapper, 0)[0]).toContain('Bia')
    expect(cardsIn(wrapper, 1)).toEqual(['Negócio 2'])
  })

  it('shows zero for a stage without deals', async () => {
    mockApi({ deals: [], summary: [] })

    const wrapper = await mountBoard()

    expect(wrapper.find('[data-testid="stage-summary"]').text()).toBe('0 negócios · R$ 0,00')
  })

  it('moves a dragged deal to the drop stage and saves it', async () => {
    const patch = mockApi()
    const wrapper = await mountBoard()

    await drag(wrapper, 0, 1)

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/1', { method: 'PATCH', body: { stage_id: 2 } })
    expect(cardsIn(wrapper, 0)).toEqual([])
    expect(cardsIn(wrapper, 1)).toEqual(['Negócio 1'])
  })

  it('does nothing when dropped on its own stage', async () => {
    const patch = mockApi()
    const wrapper = await mountBoard()

    await drag(wrapper, 0, 0)

    expect(patch).not.toHaveBeenCalled()
  })

  it('asks for the required fields instead of warning, and refreshes once they are saved', async () => {
    const detail = 'Fill in the required fields for this stage: Valor'
    mockApi({ patch: vi.fn().mockRejectedValue({ status: 422, data: { detail } }) })
    const wrapper = await mountBoard({ DealRequiredFieldsModal: true })

    await drag(wrapper, 0, 1)

    const modal = wrapper.findComponent({ name: 'DealRequiredFieldsModal' })
    expect(modal.props()).toMatchObject({ dealId: 1, stageId: 2, open: true })
    expect(toastAdd).not.toHaveBeenCalled()
    expect(cardsIn(wrapper, 0)).toEqual(['Negócio 1'])

    request.mockClear()
    modal.vm.$emit('moved', {})
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/deals', expect.anything())
  })

  it('puts the card back and warns when saving fails', async () => {
    mockApi({ patch: vi.fn().mockRejectedValue(new Error('boom')) })
    const wrapper = await mountBoard()

    await drag(wrapper, 0, 1)

    expect(cardsIn(wrapper, 0)).toEqual(['Negócio 1'])
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível mover o negócio', color: 'error' }))
  })

  it('marks in red the cards stagnated past their stage days, with the days without a change', async () => {
    const recent = new Date().toISOString()
    const fiveDaysAgo = new Date(Date.now() - 5.5 * 86_400_000).toISOString()
    const stages = PIPELINE.stages.map((s, i) => ({ ...s, rotting_days: i === 0 ? 3 : null }))
    mockApi({
      pipelines: [{ ...PIPELINE, stages }],
      deals: [
        deal(1, 1, { updated_at: fiveDaysAgo }),
        deal(2, 1, { updated_at: '2020-01-01T00:00:00Z', last_activity_updated_at: recent }),
        deal(3, 2, { updated_at: '2020-01-01T00:00:00Z' })
      ]
    })

    const wrapper = await mountBoard()

    const cards = wrapper.findAll('[data-testid="deal-card"]')
    expect(cards.map(c => c.attributes('data-rotting') ?? null)).toEqual(['true', null, null])
    expect(cards[0]!.classes()).toContain('border-error')
    expect(cards.map(c => c.find('[data-testid="deal-card-idle"]').exists() ? c.find('[data-testid="deal-card-idle"]').text() : null))
      .toEqual(['5', null, null])
    expect(cards[0]!.find('[data-testid="deal-card-idle"]').attributes('aria-label')).toBe('Parado há 5 dias')
  })

  it('shows the deal tags as color bars, with the default card fields', async () => {
    mockApi({ deals: [deal(1, 1, { tags: TAGS, corporation_name: 'Acme SA', owner_name: 'Bia' })] })
    const wrapper = await mountBoard()

    const bars = wrapper.findAll('[data-testid="deal-card-tags"] span')
    expect(bars.map(b => b.attributes('aria-label'))).toEqual(['Etiqueta Quente', 'Etiqueta Indicação'])
    expect(bars[0]!.attributes('style')).toContain('background-color: #ef4444')
    const card = wrapper.find('[data-testid="deal-card"]').text()
    expect(card).toContain('Acme SA')
    expect(card).toContain('Bia')
    expect(card).not.toContain('R$')
  })

  it('shows on the card only the fields of the company layout', async () => {
    useCompany().company.value = { ...ACME, deal_card: { card: ['value'], tooltip: [] } }
    mockApi({ deals: [deal(1, 1, { tags: TAGS, corporation_name: 'Acme SA', owner_name: 'Bia' })] })
    const wrapper = await mountBoard()

    expect(wrapper.find('[data-testid="deal-card-tags"]').exists()).toBe(false)
    const card = wrapper.find('[data-testid="deal-card"]').text()
    expect(card).toContain('R$')
    expect(card).not.toContain('Acme SA')
    expect(card).not.toContain('Bia')
  })

  it('marks each card with its next activity status', async () => {
    mockApi({ deals: [deal(1, 1), deal(2, 1, { next_activity_date: '2020-01-01' })] })
    const wrapper = await mountBoard()

    const icons = wrapper.findAll('[data-testid="deal-card"] [data-testid="deal-activity-icon"]')
    expect(icons.map(i => i.attributes('data-status'))).toEqual(['none', 'overdue'])
  })

  it('lets owners and admins open the card layout from the ⋯ menu', async () => {
    mockApi()
    const wrapper = await mountBoard()

    const items = wrapper.findComponent(UDropdownMenu).props('items') as { label: string, onSelect: () => void }[]
    expect(items.map(i => i.label)).toEqual(['Mudar layout dos cards'])
    items[0]!.onSelect()
    await flushPromises()

    expect(wrapper.findComponent(DealCardSettingsModal).props('open')).toBe(true)
  })

  it('turns the board into the stage editor, without deals, until it closes', async () => {
    mockApi()
    const wrapper = await mountBoard()

    await wrapper.find('[data-testid="edit-pipeline"]').trigger('click')
    const editor = wrapper.findComponent(PipelineEditor)
    expect(editor.props()).toMatchObject({ pipeline: PIPELINE, canDelete: true })
    expect(wrapper.find('[data-testid="deal-card"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="pipeline-picker"]').exists()).toBe(false)

    request.mockClear()
    editor.vm.$emit('saved')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/pipelines', { query: { page_size: 100 } })

    editor.vm.$emit('close')
    await flushPromises()
    expect(wrapper.findComponent(PipelineEditor).exists()).toBe(false)
    expect(wrapper.find('[data-testid="deal-card"]').exists()).toBe(true)
  })

  it('follows a duplicate to the copy and a delete back to the first pipeline', async () => {
    mockApi()
    const wrapper = await mountBoard()
    await wrapper.find('[data-testid="edit-pipeline"]').trigger('click')

    wrapper.findComponent(PipelineEditor).vm.$emit('duplicated', 8)
    await flushPromises()
    expect(useCookie('crm_pipeline').value).toBe(8)
    expect(wrapper.findComponent(PipelineEditor).props('pipeline')).toEqual(OTHER_PIPELINE)

    wrapper.findComponent(PipelineEditor).vm.$emit('deleted')
    await flushPromises()
    expect(useCookie('crm_pipeline').value).toBeFalsy()
    expect(wrapper.findComponent(PipelineEditor).exists()).toBe(false)
    expect(wrapper.findComponent(USelect).props('modelValue')).toBe(7)
  })

  it('creates a pipeline from the picker in the editor, then shows it', async () => {
    mockApi()
    const wrapper = await mountBoard()
    wrapper.findComponent(USelect).vm.$emit('update:open', true)
    await flushPromises()

    document.querySelector<HTMLButtonElement>('[data-testid="pipeline-create"]')!.click()
    await flushPromises()
    expect(wrapper.findComponent(PipelineEditor).props('pipeline')).toBeNull()

    wrapper.findComponent(PipelineEditor).vm.$emit('created', 8)
    await flushPromises()
    expect(useCookie('crm_pipeline').value).toBe(8)
    // Still open (saving its stages may have failed), now on the saved pipeline.
    expect(wrapper.findComponent(PipelineEditor).props('pipeline')).toEqual(OTHER_PIPELINE)

    wrapper.findComponent(PipelineEditor).vm.$emit('close')
    await flushPromises()
    expect(wrapper.findComponent(USelect).props('modelValue')).toBe(8)
  })

  it('hides the card settings from members', async () => {
    useCompany().company.value = { ...ACME, role: 'member' }
    mockApi()
    const wrapper = await mountBoard()

    expect(wrapper.find('[data-testid="funnel-menu"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="pipeline-picker"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="edit-pipeline"]').exists()).toBe(false)
    expect(wrapper.findComponent(DealCardSettingsModal).exists()).toBe(false)
  })

  it('opens the new deal modal on the stage whose + was clicked', async () => {
    mockApi()
    const wrapper = await mountBoard()

    expect(wrapper.findComponent(DealCreateModal).exists()).toBe(false)
    await wrapper.findAll('[data-testid="stage-add"]')[1]!.trigger('click')

    const modal = wrapper.findComponent(DealCreateModal)
    expect(modal.props()).toMatchObject({ open: true, pipelineId: 7, stageId: 2 })
  })

  it('orders the cards as picked and remembers it', async () => {
    mockApi()
    const wrapper = await mountBoard()
    const select = wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'deal-sort')!
    expect(select.props('modelValue')).toBe('-created_at')
    expect(select.props('ui')).toEqual(PICKER_UI)
    expect(select.text()).toBe('Ordem')
    expect(wrapper.find('[data-testid="deal-sort"]').classes()).not.toContain('bg-primary/10')
    expect(wrapper.findComponent(USelect).props('ui')).toEqual(PICKER_UI) // the pipeline picker

    select.vm.$emit('update:modelValue', '-value')
    await flushPromises()

    expect(select.text()).toBe('Valor: maior primeiro') // shown, in light green, without opening it
    expect(wrapper.find('[data-testid="deal-sort"]').classes()).toContain('bg-primary/10')

    expect(useCookie('crm_deal_sort').value).toBe('-value')
    expect(request).toHaveBeenCalledWith('/companies/c1/deals', { query: { pipeline_id: 7, conditions: OPEN, ordering: '-value', page_size: 100 } })
  })

  it('clears the order back to the default with the X', async () => {
    useCookie('crm_deal_sort').value = '-value'
    mockApi()
    const wrapper = await mountBoard()

    await wrapper.find('[data-testid="sort-clear"]').trigger('click')
    await flushPromises()

    expect(useCookie('crm_deal_sort').value).toBe('-created_at')
    expect(wrapper.find('[data-testid="sort-clear"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="deal-sort"]').text()).toBe('Ordem')
  })

  it('switches the board to the picked pipeline and remembers it', async () => {
    mockApi()
    const wrapper = await mountBoard()
    expect(request).toHaveBeenCalledWith('/companies/c1/pipelines', { query: { page_size: 100 } })

    wrapper.findComponent(USelect).vm.$emit('update:modelValue', 8)
    await flushPromises()

    expect(useCookie('crm_pipeline').value).toBe(8)
    expect(request).toHaveBeenCalledWith('/companies/c1/deals', { query: { pipeline_id: 8, conditions: OPEN, ordering: '-created_at', page_size: 100 } })
    expect(wrapper.findAll('[data-testid="stage-column"]').map(c => c.find('h2').text())).toEqual(['Onboarding'])
  })

  it('opens the remembered pipeline, or the first when it no longer exists', async () => {
    useCookie('crm_pipeline').value = 8 as never
    mockApi()
    let wrapper = await mountBoard()
    expect(wrapper.findComponent(USelect).props('modelValue')).toBe(8)

    clearNuxtData()
    useCookie('crm_pipeline').value = 99 as never
    wrapper = await mountBoard()
    expect(wrapper.findComponent(USelect).props('modelValue')).toBe(7)
  })

  describe('real-time events', () => {
    const settle = async () => {
      await new Promise(resolve => setTimeout(resolve, 350)) // past the debounce
      await flushPromises()
    }
    const calls = (path: string) => request.mock.calls.filter(([url]) => url === path).length

    it('refetches the board quietly on deal events, once per burst', async () => {
      mockApi()
      const wrapper = await mountBoard()
      request.mockClear()
      mockApi({ deals: [deal(1, 2)], summary: [{ stage_id: 2, count: 1, total_value: '1500.00' }] })

      realtime.push({ kind: 'deal' })
      realtime.push({ kind: 'deal' })
      await flushPromises()
      expect(wrapper.find('[data-testid="stage-column"]').exists()).toBe(true) // no skeleton
      await settle()

      expect(calls('/companies/c1/deals')).toBe(1)
      expect(calls('/companies/c1/pipelines')).toBe(0)
      expect(cardsIn(wrapper, 1)).toEqual(['Negócio 1'])
    })

    it('refetches the pipelines (and so the board) on pipeline events and after a reconnect', async () => {
      mockApi()
      await mountBoard()

      for (const kind of ['pipeline', 'resync']) {
        request.mockClear()
        realtime.push({ kind })
        await settle()
        expect(calls('/companies/c1/pipelines')).toBe(1)
        expect(calls('/companies/c1/deals')).toBe(1)
      }
    })

    it('ignores unknown events', async () => {
      mockApi()
      await mountBoard()
      request.mockClear()

      realtime.push({ kind: 'person' })
      await settle()

      expect(request).not.toHaveBeenCalled()
    })

    it('waits for the editor to close before refetching', async () => {
      mockApi()
      const wrapper = await mountBoard()
      await wrapper.find('[data-testid="edit-pipeline"]').trigger('click')
      request.mockClear()

      realtime.push({ kind: 'deal' })
      await settle()
      expect(request).not.toHaveBeenCalled()

      wrapper.findComponent(PipelineEditor).vm.$emit('close')
      await flushPromises()
      expect(calls('/companies/c1/deals')).toBe(1)
    })

    it('waits for a drag to end before refetching', async () => {
      mockApi()
      const wrapper = await mountBoard()
      const card = wrapper.find('[data-testid="deal-card"]')
      await card.trigger('dragstart')
      request.mockClear()

      realtime.push({ kind: 'deal' })
      await settle()
      expect(request).not.toHaveBeenCalled()

      await card.trigger('dragend')
      await flushPromises()
      expect(calls('/companies/c1/deals')).toBe(1)
    })
  })

  describe('filters', () => {
    async function openFilters(wrapper: Awaited<ReturnType<typeof mountSuspended>>) {
      await wrapper.find('[data-testid="filter-menu"]').trigger('click')
      await flushPromises()
    }
    const options = () => [...document.querySelectorAll<HTMLButtonElement>('[data-testid="filter-option"]')]
    const option = (label: string) => options().find(o => o.textContent?.trim() === label)!
    async function showTab(label: string) {
      const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes(label))!
      tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
      await flushPromises()
    }
    const boardQuery = () => request.mock.calls.filter(([url]) => url === '/companies/c1/deals').at(-1)![1].query

    it('shows the open deals by default, with the built-in filters under Outros', async () => {
      mockApi()
      const wrapper = await mountBoard()
      expect(wrapper.find('[data-testid="filter-menu"]').text()).toBe('Filtro')
      expect(wrapper.find('[data-testid="filter-menu"]').classes()).not.toContain('bg-primary/10')
      expect(wrapper.find('[data-testid="filter-menu"]').attributes('aria-label')).toBe('Filtro: Todos os negócios abertos')

      await openFilters(wrapper)
      expect(options().map(o => o.textContent?.trim())).toEqual([
        'Todos os negócios abertos', 'Negócios ganhos', 'Negócios perdidos', 'Todos os negócios',
        'Com atividade atrasada', 'Sem atividade agendada', 'Grandes contas'
      ])
      expect(document.body.textContent).toContain('Personalizados')
      expect(request).toHaveBeenCalledWith('/companies/c1/filters', { query: { page_size: 100, scope: 'funnel' } })
      expect(options().filter(o => o.classList.contains('bg-primary/10')).map(o => o.textContent?.trim())).toEqual(['Todos os negócios abertos'])
    })

    it('filters the board by a user from the Usuários tab and remembers it', async () => {
      mockApi()
      const wrapper = await mountBoard()
      await openFilters(wrapper)
      await showTab('Usuários')
      expect(options().map(o => o.textContent?.trim())).toEqual(['Ana', 'bia@acme.com'])

      option('Ana').click()
      await flushPromises()

      expect(useCookie('crm_deal_filter').value).toBe('user:3')
      expect(JSON.parse(boardQuery().conditions)).toEqual({
        all: [{ entity: 'deal', field: 'status', operator: 'is', value: 'open' }, { entity: 'deal', field: 'owner', operator: 'is', value: 3 }],
        any: []
      })
      expect(request).toHaveBeenCalledWith('/companies/c1/deals/summary', { query: { pipeline_id: 7, conditions: boardQuery().conditions } })
      expect(wrapper.find('[data-testid="filter-menu"]').attributes('aria-label')).toBe('Filtro: Ana')
      expect(wrapper.find('[data-testid="filter-menu"]').text()).toBe('Ana') // shown, in light green, without opening it
      expect(wrapper.find('[data-testid="filter-menu"]').classes()).toContain('bg-primary/10')

      await wrapper.find('[data-testid="filter-clear"]').trigger('click')
      await flushPromises()
      expect(useCookie('crm_deal_filter').value).toBe('open')
      expect(wrapper.find('[data-testid="filter-menu"]').text()).toBe('Filtro')
      expect(wrapper.find('[data-testid="filter-menu"]').classes()).not.toContain('bg-primary/10')
      expect(wrapper.find('[data-testid="filter-clear"]').exists()).toBe(false)
    })

    it('applies a saved filter as it was saved', async () => {
      useCookie('crm_deal_filter').value = 'saved:9'
      mockApi()
      await mountBoard()

      expect(JSON.parse(boardQuery().conditions)).toEqual(SAVED[0]!.conditions)
    })

    it('marks won and lost deals, and never shows them as stagnated', async () => {
      useCookie('crm_deal_filter').value = 'all'
      useCookie('crm_pipeline').value = 7
      const old = { updated_at: '2020-01-01T00:00:00Z' }
      mockApi({
        deals: [deal(1, 1, { status: 'won', ...old }), deal(2, 1, { status: 'lost', ...old }), deal(3, 1, old)],
        pipelines: [{ ...PIPELINE, stages: [{ ...PIPELINE.stages[0]!, rotting_days: 3 }] }]
      })
      const wrapper = await mountBoard()

      expect(JSON.parse(boardQuery().conditions)).toEqual({ all: [], any: [] })
      const cards = wrapper.findAll('[data-testid="deal-card"]')
      expect(cards.map(c => c.find('[data-testid="deal-card-status"]').exists() ? c.find('[data-testid="deal-card-status"]').text() : null))
        .toEqual(['Ganho', 'Perdido', null])
      expect(cards.map(c => c.attributes('data-rotting') ?? null)).toEqual([null, null, 'true'])
    })

    it('falls back to the open deals when the remembered filter no longer exists', async () => {
      useCookie('crm_deal_filter').value = 'saved:404'
      mockApi()
      const wrapper = await mountBoard()

      expect(boardQuery().conditions).toBe(OPEN)
      expect(wrapper.find('[data-testid="filter-menu"]').attributes('aria-label')).toBe('Filtro: Todos os negócios abertos')
      expect(wrapper.find('[data-testid="filter-menu"]').text()).toBe('Filtro')
      expect(wrapper.find('[data-testid="filter-clear"]').exists()).toBe(false)
    })

    it('stars filters into the Favoritos tab', async () => {
      const put = vi.fn()
      mockApi({ favorites: ['won', 'list:lost'], put })
      const wrapper = await mountBoard()
      await openFilters(wrapper)
      expect(options().map(o => o.textContent?.trim())).toEqual(['Negócios ganhos']) // opens on the favorites

      await showTab('Outros')
      document.querySelectorAll<HTMLButtonElement>('[data-testid="filter-favorite"]')[6]!.click() // Grandes contas
      await flushPromises()

      expect(put).toHaveBeenCalledWith('/companies/c1/filters/favorites', { method: 'PUT', body: { keys: ['won', 'list:lost', 'saved:9'] } }) // the list's favorite is kept
      await showTab('Favoritos')
      expect(options().map(o => o.textContent?.trim())).toEqual(['Negócios ganhos', 'Grandes contas'])
    })

    it('creates a custom filter from the menu and applies it', async () => {
      mockApi()
      const wrapper = await mountBoard()
      await openFilters(wrapper)

      document.querySelector<HTMLButtonElement>('[data-testid="filter-create"]')!.click()
      await flushPromises()
      const modal = wrapper.findComponent(DealFilterModal)
      expect(modal.props()).toMatchObject({ open: true, filter: null, members: MEMBERS })
      expect(modal.props('stages')).toEqual([
        { value: 1, label: 'Vendas · Qualificação' }, { value: 2, label: 'Vendas · Proposta' }, { value: 3, label: 'Pós-venda · Onboarding' }
      ])

      modal.vm.$emit('saved', SAVED[0])
      await flushPromises()
      expect(useCookie('crm_deal_filter').value).toBe('saved:9')
      expect(JSON.parse(boardQuery().conditions)).toEqual(SAVED[0]!.conditions)
    })

    it('edits the saved filters the user may change, and drops a deleted active one', async () => {
      useState('auth-user').value = { id: 4, email: 'bia@acme.com', name: null, joined_at: '' }
      useCompany().company.value = { ...ACME, role: 'member' }
      useCookie('crm_deal_filter').value = 'saved:9'
      mockApi()
      const wrapper = await mountBoard()
      await openFilters(wrapper)
      expect(document.querySelector('[data-testid="filter-edit"]')).toBeNull() // Ana's company filter, Bia is a member

      useCompany().company.value = ACME // owner
      await flushPromises()
      document.querySelector<HTMLButtonElement>('[data-testid="filter-edit"]')!.click()
      await flushPromises()
      const modal = wrapper.findComponent(DealFilterModal)
      expect(modal.props('filter')).toEqual(SAVED[0])

      modal.vm.$emit('deleted', 9)
      await flushPromises()
      expect(useCookie('crm_deal_filter').value).toBe('open')
    })

    it('edits the active filter from the pencil beside the menu, off for filters the user can\'t change', async () => {
      useState('auth-user').value = { id: 4, email: 'bia@acme.com', name: null, joined_at: '' }
      useCompany().company.value = { ...ACME, role: 'member' }
      useCookie('crm_deal_filter').value = 'saved:9'
      mockApi()
      const wrapper = await mountBoard()
      const pencil = () => wrapper.find('[data-testid="filter-edit-active"]')
      expect(pencil().attributes('disabled')).toBeDefined() // Ana's company filter, Bia is a member

      useCompany().company.value = ACME // owner
      await flushPromises()
      await pencil().trigger('click')
      await flushPromises()
      expect(wrapper.findComponent(DealFilterModal).props()).toMatchObject({ open: true, filter: SAVED[0] })

      wrapper.findComponent(DealFilterModal).vm.$emit('update:open', false)
      await openFilters(wrapper)
      await showTab('Outros')
      option('Negócios ganhos').click() // a built-in one
      await flushPromises()
      expect(pencil().attributes('disabled')).toBeDefined()
    })

    it('puts the star back and warns when saving the favorites fails', async () => {
      mockApi({ put: vi.fn().mockRejectedValue(new Error('offline')) })
      const wrapper = await mountBoard()
      await openFilters(wrapper)

      document.querySelector<HTMLButtonElement>('[data-testid="filter-favorite"]')!.click()
      await flushPromises()

      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível salvar o favorito' }))
      expect(document.querySelector('[data-testid="filter-favorite"]')!.getAttribute('aria-pressed')).toBe('false')
      await showTab('Favoritos')
      expect(document.querySelector('[data-testid="filter-empty"]')!.textContent).toContain('Marque filtros com a estrela')
    })
  })

  it('tells the user when there is no company', async () => {
    useCompany().company.value = null

    const wrapper = await mountBoard()

    expect(wrapper.text()).toContain('Você ainda não participa de nenhuma empresa.')
    expect(request).not.toHaveBeenCalled()
  })
})
