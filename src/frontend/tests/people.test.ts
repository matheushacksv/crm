import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import UPagination from '@nuxt/ui/components/Pagination.vue'
import PeoplePage from '~/pages/people/index.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const ANA = {
  id: 1,
  name: 'Ana Souza',
  corporation_name: 'Acme Ltda',
  owner_name: 'Bia',
  phones: [
    { number: '+5511988887777', type: 'work', is_primary: false },
    { number: '+5511999998888', type: 'mobile', is_primary: true }
  ],
  emails: [{ email: 'ana@acme.com', type: 'work', is_primary: true }],
  open_deals_count: 2
}
const CAIO = { ...ANA, id: 2, name: 'Caio', corporation_name: null, owner_name: null, phones: [], emails: [], open_deals_count: 0 }

function serve(results: unknown[], count = results.length) {
  request.mockResolvedValue({ count, next: null, previous: null, results })
}

function rows() {
  return [...document.querySelectorAll('[data-testid="people-table"] tbody tr')].map(tr =>
    [...tr.querySelectorAll('td')].map(td => td.textContent?.trim()))
}

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  const wrapper = await mountSuspended(PeoplePage, { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

describe('people list', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    clearNuxtData('people')
  })

  afterEach(() => {
    mounted?.unmount()
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('lists people with their primary phone and e-mail', async () => {
    serve([ANA, CAIO])
    await mountPage()

    expect(request).toHaveBeenCalledWith('/companies/c1/people', { query: { search: undefined, page: 1, page_size: 20 } })
    expect(rows()).toEqual([
      ['Ana Souza', 'Acme Ltda', formatPhone('+5511999998888'), 'ana@acme.com', 'Bia', '2'],
      ['Caio', '—', '—', '—', '—', '0']
    ])
    expect(document.querySelector('[data-testid="people-table"] tbody a')!.getAttribute('href')).toBe('/people/1')
  })

  it('says when nobody is found', async () => {
    serve([])
    await mountPage()

    expect(document.body.textContent).toContain('Nenhuma pessoa encontrada.')
  })

  it('searches after the user stops typing, back on the first page', async () => {
    serve([ANA], 45)
    const wrapper = await mountPage()
    wrapper.findComponent(UPagination).vm.$emit('update:page', 3)
    await flushPromises()
    vi.useFakeTimers()

    await wrapper.find('input[aria-label="Buscar pessoas"]').setValue(' ana ')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/people', { query: { search: 'ana', page: 1, page_size: 20 } })
  })

  it('pages through more than 20 people', async () => {
    serve([ANA], 45)
    const wrapper = await mountPage()

    wrapper.findComponent(UPagination).vm.$emit('update:page', 2)
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/people', { query: { search: undefined, page: 2, page_size: 20 } })
  })

  it('hides the pagination on a single page', async () => {
    serve([ANA])
    const wrapper = await mountPage()

    expect(wrapper.findComponent(UPagination).exists()).toBe(false)
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})
