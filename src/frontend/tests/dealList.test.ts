import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import UApp from '@nuxt/ui/components/App.vue'
import USelect from '@nuxt/ui/components/Select.vue'
import { defineComponent, h } from 'vue'
import DealBulkEditPanel from '~/components/DealBulkEditPanel.vue'
import DealsPage from '~/pages/deals/index.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const PIPELINES = [
  { id: 1, name: 'Vendas', stages: [{ id: 11, name: 'Qualificado' }, { id: 12, name: 'Proposta' }] },
  { id: 2, name: 'Pós-venda', stages: [{ id: 21, name: 'Onboarding' }] }
]
const DEAL = {
  id: 7,
  name: 'Wagner Vinicius - CRM',
  value: '1500.00',
  status: 'won',
  pipeline_id: 1,
  stage_id: 12,
  person_name: 'Wagner Vinicius',
  corporation_name: null,
  owner_name: 'Wagner Vinicius',
  next_activity_at: '2026-12-20T13:00:00Z',
  created_at: '2026-12-01T13:00:00Z'
}

const SAVED = { id: 9, name: 'Grandes contas', visibility: 'private', conditions: { all: [], any: [] }, owner_id: 1, owner_name: 'Wagner Vinicius' }
const OPEN = JSON.stringify({ all: [{ entity: 'deal', field: 'status', operator: 'is', value: 'open' }], any: [] })
const WON = JSON.stringify({ all: [{ entity: 'deal', field: 'status', operator: 'is', value: 'won' }], any: [] })

const DEAL2 = { ...DEAL, id: 8, name: 'Wagner Vinicius - Site' }

let deals = { count: 1, next: null, previous: null, results: [DEAL] as unknown[] }
let nextDeals: unknown[] = [] // page 2
let favorites: string[] = []
const put = vi.fn()
const post = vi.fn()

// The table is its own scroller: `left` is how many pixels are still below the visible part.
async function scrollTable(left: number) {
  const el = document.querySelector<HTMLElement>('[data-testid="deals-table"]')!
  Object.defineProperties(el, { scrollHeight: { value: 2000, configurable: true }, clientHeight: { value: 500, configurable: true } })
  el.scrollTop = 1500 - left
  el.dispatchEvent(new Event('scroll'))
  await flushPromises()
}

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

function serve() {
  request.mockImplementation(async (url: string, opts?: { method?: string, query?: { page?: number } }) => {
    if (opts?.method === 'PUT') return put(url, opts)
    if (opts?.method === 'POST') return post(url, opts)
    if (url.endsWith('/pipelines')) return page(PIPELINES)
    if (url.endsWith('/members')) return page([])
    if (url.endsWith('/filters')) return page([SAVED])
    if (url.endsWith('/filters/favorites')) return { keys: favorites }
    if (url.endsWith('/deals')) return structuredClone(opts?.query?.page === 2 ? { ...deals, results: nextDeals } : deals)
    throw new Error(`unexpected ${url}`)
  })
}

function rows() {
  return [...document.querySelectorAll('[data-testid="deals-table"] tbody tr')].map(tr =>
    [...tr.querySelectorAll('td')].map(td => td.textContent?.trim()))
}

const lastQuery = () => request.mock.calls.filter(([url]) => url.endsWith('/deals')).at(-1)![1].query

// UApp provides what the view toggle's tooltips need, as in the real app.
const Page = defineComponent(() => () => h(UApp, null, () => h(DealsPage)))

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  const wrapper = await mountSuspended(Page, { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

const picker = (wrapper: Awaited<ReturnType<typeof mountPage>>) =>
  wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'list-pipeline')!

describe('deal list', () => {
  beforeEach(() => {
    request.mockReset()
    deals = { count: 1, next: null, previous: null, results: [DEAL] }
    nextDeals = []
    favorites = []
    put.mockReset()
    post.mockReset()
    toastAdd.mockReset()
    serve()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    useCookie('crm_deal_list_pipeline').value = null
    useCookie('crm_deal_list_sort').value = null
    useCookie('crm_deal_list_filter').value = null
    clearNuxtData()
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('lists the deals of every pipeline, newest first', async () => {
    await mountPage()

    expect(request).toHaveBeenCalledWith('/companies/c1/deals', {
      query: { search: undefined, pipeline_id: undefined, conditions: OPEN, ordering: '-created_at', page: 1, page_size: 50 }
    })
    expect(rows()).toEqual([[
      '', 'Wagner Vinicius - CRM', formatMoney('1500.00'), 'Wagner Vinicius', '—', 'Vendas · Proposta', 'Ganho',
      'Wagner Vinicius', formatDate(DEAL.next_activity_at), formatDate(DEAL.created_at)
    ]])
    expect(document.querySelector('[data-testid="deals-table"] tbody a')!.getAttribute('href')).toBe('/deals/7')
  })

  it('shows one pipeline and remembers it', async () => {
    const wrapper = await mountPage()

    picker(wrapper).vm.$emit('update:modelValue', 1)
    await flushPromises()

    expect(lastQuery()).toMatchObject({ pipeline_id: 1, page: 1 })
    expect(rows()[0]![5]).toBe('Proposta')
    expect(useCookie('crm_deal_list_pipeline').value).toBe(1)
    expect(picker(wrapper).props('ui')).toEqual(PICKER_UI)
  })

  it('falls back to every pipeline for an unknown remembered one', async () => {
    useCookie('crm_deal_list_pipeline').value = 99 as never
    await mountPage()

    expect(lastQuery()).toMatchObject({ pipeline_id: undefined })
  })

  it('sorts by a column, flipping on the next click', async () => {
    const wrapper = await mountPage()

    await wrapper.find('[data-testid="sort-value"]').trigger('click')
    await flushPromises()
    expect(lastQuery()).toMatchObject({ ordering: 'value' })

    await wrapper.find('[data-testid="sort-value"]').trigger('click')
    await flushPromises()
    expect(lastQuery()).toMatchObject({ ordering: '-value' })
    expect(useCookie('crm_deal_list_sort').value).toBe('-value')
  })

  it('searches after the user stops typing', async () => {
    const wrapper = await mountPage()
    vi.useFakeTimers()

    await wrapper.find('input[aria-label="Buscar negócios"]').setValue(' wagner ')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    vi.useRealTimers()

    expect(lastQuery()).toMatchObject({ search: 'wagner', page: 1 })
  })

  it('loads the next page as the list scrolls down, and from the button', async () => {
    deals.count = 3
    nextDeals = [DEAL2]
    const wrapper = await mountPage()
    expect(rows()).toHaveLength(1)

    await scrollTable(500)
    expect(lastQuery()).toMatchObject({ page: 1 }) // not near the end yet

    await scrollTable(150)
    expect(lastQuery()).toMatchObject({ page: 2 })
    expect(rows().map(r => r[1])).toEqual(['Wagner Vinicius - CRM', 'Wagner Vinicius - Site'])

    await wrapper.find('[data-testid="load-more"]').trigger('click')
    await flushPromises()
    expect(lastQuery()).toMatchObject({ page: 3 })
    expect(rows()).toHaveLength(3)
    expect(wrapper.find('[data-testid="load-more"]').exists()).toBe(false)
  })

  it('drops a next page that arrives after the list changed', async () => {
    deals.count = 2
    nextDeals = [DEAL2]
    const wrapper = await mountPage()
    let release!: () => void
    const held = new Promise<void>((resolve) => { release = resolve })
    const served = request.getMockImplementation()!
    request.mockImplementation(async (url: string, opts?: { query?: { page?: number } }) => {
      if (opts?.query?.page === 2) await held
      return served(url, opts)
    })

    await wrapper.find('[data-testid="load-more"]').trigger('click') // still in flight after the sort
    await wrapper.find('[data-testid="sort-value"]').trigger('click')
    await flushPromises()
    release()
    await flushPromises()

    expect(rows()).toHaveLength(1)
  })

  it('tells when the next page fails', async () => {
    deals.count = 2
    const wrapper = await mountPage()
    request.mockRejectedValueOnce(new Error('boom'))

    await wrapper.find('[data-testid="load-more"]').trigger('click')
    await flushPromises()

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível carregar mais negócios', color: 'error' }))
    expect(rows()).toHaveLength(1)
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })

  it('links the kanban and the list', async () => {
    await mountPage()

    const links = [...document.querySelectorAll('[data-testid="deal-view-toggle"] a')]
    expect(links.map(a => [a.getAttribute('href'), a.getAttribute('aria-label')])).toEqual([['/', 'Kanban'], ['/deals', 'Lista']])
  })

  describe('filters', () => {
    const options = () => [...document.querySelectorAll<HTMLButtonElement>('[data-testid="filter-option"]')]
    async function openFilters(wrapper: Awaited<ReturnType<typeof mountPage>>) {
      await wrapper.find('[data-testid="filter-menu"]').trigger('click')
      await flushPromises()
    }

    it('loads only the list\'s saved filters and shows the open deals by default', async () => {
      await mountPage()

      expect(request).toHaveBeenCalledWith('/companies/c1/filters', { query: { page_size: 100, scope: 'list' } })
      expect(lastQuery()).toMatchObject({ conditions: OPEN })
    })

    it('filters the list, remembers it and clears it with the X', async () => {
      const wrapper = await mountPage()

      await openFilters(wrapper)
      options().find(o => o.textContent?.trim() === 'Negócios ganhos')!.click()
      await flushPromises()

      expect(lastQuery()).toMatchObject({ conditions: WON, page: 1 })
      expect(useCookie('crm_deal_list_filter').value).toBe('won')

      await wrapper.find('[data-testid="filter-clear"]').trigger('click')
      await flushPromises()
      expect(lastQuery()).toMatchObject({ conditions: OPEN })
    })

    it('keeps its favorites apart from the kanban\'s', async () => {
      favorites = ['won', 'list:lost']
      const wrapper = await mountPage()
      await openFilters(wrapper)
      expect(options().map(o => o.textContent?.trim())).toEqual(['Negócios perdidos']) // only the list's

      const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes('Outros'))!
      tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
      await flushPromises()
      document.querySelectorAll<HTMLButtonElement>('[data-testid="filter-favorite"]')[1]!.click() // Negócios ganhos
      await flushPromises()

      expect(put).toHaveBeenCalledWith('/companies/c1/filters/favorites', { method: 'PUT', body: { keys: ['won', 'list:lost', 'list:won'] } })
    })
  })

  it('clears the order back to the newest first', async () => {
    useCookie('crm_deal_list_sort').value = 'value'
    const wrapper = await mountPage()

    await wrapper.find('[data-testid="sort-clear"]').trigger('click')
    await flushPromises()

    expect(lastQuery()).toMatchObject({ ordering: '-created_at' })
    expect(wrapper.find('[data-testid="sort-clear"]').exists()).toBe(false)
  })

  describe('selection', () => {
    const box = (testid: string, i = 0) => document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)[i]!
    const bar = () => document.querySelector('[data-testid="selection-bar"]')?.textContent ?? ''
    async function click(el: HTMLElement) {
      el.click()
      await flushPromises()
    }

    beforeEach(() => {
      deals = { count: 2, next: null, previous: null, results: [DEAL, DEAL2] }
      post.mockResolvedValue({ count: 1 })
    })

    it('deletes the picked rows after a confirmation', async () => {
      await mountPage()
      expect(bar()).toBe('')

      await click(box('select-row', 1))
      expect(bar()).toContain('1 negócio selecionado')

      await click(box('selection-delete'))
      expect(post).not.toHaveBeenCalled()
      expect(box('selection-delete').textContent).toContain('Confirmar exclusão')

      const fetches = request.mock.calls.length
      await click(box('selection-delete'))
      expect(post).toHaveBeenCalledWith('/companies/c1/deals/bulk-delete', { method: 'POST', body: { selection: { ids: [8] } } })
      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '1 negócio excluído', color: 'success' }))
      expect(request.mock.calls.length).toBeGreaterThan(fetches) // reloaded
      expect(bar()).toBe('')
    })

    it('selects every matching deal, minus the ones left out', async () => {
      deals.count = 30
      post.mockResolvedValue({ count: 29 })
      await mountPage()

      await click(box('select-all'))
      expect(bar()).toContain('30 negócios selecionados')
      expect(box('select-row').getAttribute('data-state')).toBe('checked')

      await click(box('select-row'))
      expect(bar()).toContain('29 negócios selecionados')
      expect(box('select-all').getAttribute('data-state')).toBe('indeterminate')

      await click(box('selection-delete'))
      await click(box('selection-delete'))
      expect(post).toHaveBeenCalledWith('/companies/c1/deals/bulk-delete', {
        method: 'POST',
        body: { selection: { all: true, pipeline_id: undefined, conditions: JSON.parse(OPEN), search: undefined, exclude_ids: [7] } }
      })
      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '29 negócios excluídos' }))
    })

    it('clears the selection from the button, the header box and a new filter', async () => {
      const wrapper = await mountPage()

      await click(box('select-row'))
      await click(box('selection-clear'))
      expect(bar()).toBe('')

      await click(box('select-row'))
      await click(box('select-all'))
      expect(bar()).toBe('')

      await click(box('select-all'))
      await wrapper.find('[data-testid="sort-value"]').trigger('click')
      await flushPromises()
      expect(bar()).toBe('')
    })

    it('edits the picked deals in the side panel and reloads after saving', async () => {
      deals.count = 30
      const wrapper = await mountPage()
      await click(box('select-all'))
      await click(box('select-row'))

      await click(box('selection-edit'))
      const panel = wrapper.findComponent(DealBulkEditPanel)
      expect(panel.props()).toMatchObject({
        open: true,
        count: 29,
        selection: { all: true, conditions: JSON.parse(OPEN), exclude_ids: [7] },
        pipelines: PIPELINES
      })

      const fetches = request.mock.calls.length
      panel.vm.$emit('saved')
      await flushPromises()
      expect(request.mock.calls.length).toBeGreaterThan(fetches)
      expect(bar()).toBe('')
    })

    it('does not delete more than the API allows', async () => {
      deals.count = 1001
      await mountPage()

      await click(box('select-all'))

      expect(box('selection-delete').hasAttribute('disabled')).toBe(true)
      expect(box('selection-edit').hasAttribute('disabled')).toBe(true)
    })

    it('tells when the deletion fails and keeps the selection', async () => {
      post.mockRejectedValue(new Error('boom'))
      await mountPage()

      await click(box('select-row'))
      await click(box('selection-delete'))
      await click(box('selection-delete'))

      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível excluir os negócios', color: 'error' }))
      expect(bar()).toContain('1 negócio selecionado')
      expect(box('selection-delete').textContent).toContain('Excluir')
    })
  })
})
