import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import UApp from '@nuxt/ui/components/App.vue'
import UPagination from '@nuxt/ui/components/Pagination.vue'
import USelect from '@nuxt/ui/components/Select.vue'
import { defineComponent, h } from 'vue'
import DealsPage from '~/pages/deals/index.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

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

let deals = { count: 1, next: null, previous: null, results: [DEAL] as unknown[] }
let favorites: string[] = []
const put = vi.fn()

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

function serve() {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method === 'PUT') return put(url, opts)
    if (url.endsWith('/pipelines')) return page(PIPELINES)
    if (url.endsWith('/members')) return page([])
    if (url.endsWith('/filters')) return page([SAVED])
    if (url.endsWith('/filters/favorites')) return { keys: favorites }
    if (url.endsWith('/deals')) return structuredClone(deals)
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
    favorites = []
    put.mockReset()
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
      query: { search: undefined, pipeline_id: undefined, conditions: OPEN, ordering: '-created_at', page: 1, page_size: 20 }
    })
    expect(rows()).toEqual([[
      'Wagner Vinicius - CRM', formatMoney('1500.00'), 'Wagner Vinicius', '—', 'Vendas · Proposta', 'Ganho',
      'Wagner Vinicius', formatDate(DEAL.next_activity_at), formatDate(DEAL.created_at)
    ]])
    expect(document.querySelector('[data-testid="deals-table"] tbody a')!.getAttribute('href')).toBe('/deals/7')
  })

  it('shows one pipeline and remembers it', async () => {
    const wrapper = await mountPage()

    picker(wrapper).vm.$emit('update:modelValue', 1)
    await flushPromises()

    expect(lastQuery()).toMatchObject({ pipeline_id: 1, page: 1 })
    expect(rows()[0]![4]).toBe('Proposta')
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

  it('pages through more than 20 deals', async () => {
    deals.count = 45
    const wrapper = await mountPage()

    wrapper.findComponent(UPagination).vm.$emit('update:page', 2)
    await flushPromises()

    expect(lastQuery()).toMatchObject({ page: 2 })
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

    it('filters the list, back on the first page, remembers it and clears it with the X', async () => {
      deals.count = 45
      const wrapper = await mountPage()
      wrapper.findComponent(UPagination).vm.$emit('update:page', 2)
      await flushPromises()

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
})
