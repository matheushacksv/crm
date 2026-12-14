import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import UPagination from '@nuxt/ui/components/Pagination.vue'
import CorporationsPage from '~/pages/corporations/index.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const ACME = {
  id: 1,
  name: 'Acme Ltda',
  city: 'São Paulo',
  state: 'SP',
  owner_name: 'Bia',
  phones: [
    { number: '+551133334444', is_primary: false },
    { number: '+551144445555', is_primary: true }
  ],
  emails: [{ email: 'contato@acme.com', is_primary: true }],
  people_count: 3,
  open_deals_count: 2
}
const GLOBEX = { ...ACME, id: 2, name: 'Globex', city: '', state: '', owner_name: null, phones: [], emails: [], people_count: 0, open_deals_count: 0 }

function serve(results: unknown[], count = results.length) {
  request.mockResolvedValue({ count, next: null, previous: null, results })
}

function rows() {
  return [...document.querySelectorAll('[data-testid="corporations-table"] tbody tr')].map(tr =>
    [...tr.querySelectorAll('td')].map(td => td.textContent?.trim()))
}

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  const wrapper = await mountSuspended(CorporationsPage, { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

describe('corporations list', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    clearNuxtData('corporations')
  })

  afterEach(() => {
    mounted?.unmount()
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('lists corporations with their city and primary contacts', async () => {
    serve([ACME, GLOBEX])
    await mountPage()

    expect(request).toHaveBeenCalledWith('/companies/c1/corporations', { query: { search: undefined, page: 1, page_size: 20 } })
    expect(rows()).toEqual([
      ['Acme Ltda', 'São Paulo/SP', '(11) 4444-5555', 'contato@acme.com', 'Bia', '3', '2'],
      ['Globex', '—', '—', '—', '—', '0', '0']
    ])
    expect(document.querySelector('[data-testid="corporations-table"] tbody a')!.getAttribute('href')).toBe('/corporations/1')
  })

  it('says when nothing is found', async () => {
    serve([])
    await mountPage()

    expect(document.body.textContent).toContain('Nenhuma empresa encontrada.')
  })

  it('searches after the user stops typing, back on the first page', async () => {
    serve([ACME], 45)
    const wrapper = await mountPage()
    wrapper.findComponent(UPagination).vm.$emit('update:page', 3)
    await flushPromises()
    vi.useFakeTimers()

    await wrapper.find('input[aria-label="Buscar empresas"]').setValue(' acme ')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/corporations', { query: { search: 'acme', page: 1, page_size: 20 } })
  })

  it('pages through more than 20 corporations, and hides the pagination on one page', async () => {
    serve([ACME], 45)
    const wrapper = await mountPage()

    wrapper.findComponent(UPagination).vm.$emit('update:page', 2)
    await flushPromises()
    expect(request).toHaveBeenLastCalledWith('/companies/c1/corporations', { query: { search: undefined, page: 2, page_size: 20 } })

    mounted!.unmount()
    clearNuxtData('corporations')
    serve([ACME])
    expect((await mountPage()).findComponent(UPagination).exists()).toBe(false)
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})
