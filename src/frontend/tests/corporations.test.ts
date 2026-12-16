import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import CorporationBulkEditPanel from '~/components/CorporationBulkEditPanel.vue'
import CorporationsPage from '~/pages/corporations/index.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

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

const post = vi.fn()

function serve(results: unknown[], count = results.length, next: unknown[] = []) {
  request.mockImplementation(async (url: string, opts?: { method?: string, query?: { page?: number } }) => {
    if (opts?.method === 'POST') return post(url, opts)
    return { count, next: null, previous: null, results: opts?.query?.page === 2 ? next : results }
  })
}

function rows() {
  return [...document.querySelectorAll('[data-testid="corporations-table"] tbody tr')].map(tr =>
    [...tr.querySelectorAll('td')].map(td => td.textContent?.trim()))
}

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  // UApp provides what the selection bar's tooltip needs, as in the real app.
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(CorporationsPage))), { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

describe('corporations list', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    post.mockReset()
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

    expect(request).toHaveBeenCalledWith('/companies/c1/corporations', { query: { search: undefined, page: 1, page_size: 50 } })
    expect(rows()).toEqual([
      ['', 'Acme Ltda', 'São Paulo/SP', '(11) 4444-5555', 'contato@acme.com', 'Bia', '3', '2'],
      ['', 'Globex', '—', '—', '—', '—', '0', '0']
    ])
    expect(document.querySelector('[data-testid="corporations-table"] tbody a')!.getAttribute('href')).toBe('/corporations/1')
  })

  it('says when nothing is found', async () => {
    serve([])
    await mountPage()

    expect(document.body.textContent).toContain('Nenhuma empresa encontrada.')
  })

  it('searches after the user stops typing', async () => {
    serve([ACME], 45)
    const wrapper = await mountPage()
    vi.useFakeTimers()

    await wrapper.find('input[aria-label="Buscar empresas"]').setValue(' acme ')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/corporations', { query: { search: 'acme', page: 1, page_size: 50 } })
  })

  it('loads the next page from the button at the end of the list', async () => {
    serve([ACME], 2, [GLOBEX])
    const wrapper = await mountPage()

    await wrapper.find('[data-testid="load-more"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/corporations', { query: { search: undefined, page: 2, page_size: 50 } })
    expect(rows().map(r => r[1])).toEqual(['Acme Ltda', 'Globex'])
    expect(wrapper.find('[data-testid="load-more"]').exists()).toBe(false)
  })

  describe('selection', () => {
    const box = (testid: string, i = 0) => document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)[i]!
    const bar = () => document.querySelector('[data-testid="selection-bar"]')?.textContent ?? ''
    async function click(el: HTMLElement) {
      el.click()
      await flushPromises()
    }

    it('deletes the picked corporations after a confirmation', async () => {
      serve([ACME, GLOBEX])
      post.mockResolvedValue({ count: 1 })
      await mountPage()

      await click(box('select-row', 1))
      expect(bar()).toContain('1 empresa selecionada')
      await click(box('selection-delete'))
      await click(box('selection-delete'))

      expect(post).toHaveBeenCalledWith('/companies/c1/corporations/bulk-delete', { method: 'POST', body: { selection: { ids: [2] } } })
      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '1 empresa excluída', color: 'success' }))
      expect(bar()).toBe('')
    })

    it('selects every match, minus the ones left out, and edits them', async () => {
      serve([ACME, GLOBEX], 30)
      post.mockResolvedValue({ count: 29 })
      const wrapper = await mountPage()

      await click(box('select-all'))
      await click(box('select-row'))
      expect(bar()).toContain('29 empresas selecionadas')

      await click(box('selection-edit'))
      const panel = wrapper.findComponent(CorporationBulkEditPanel)
      expect(panel.props()).toMatchObject({ open: true, count: 29, selection: { all: true, search: undefined, exclude_ids: [1] } })

      const fetches = request.mock.calls.length
      panel.vm.$emit('saved')
      await flushPromises()
      expect(request.mock.calls.length).toBeGreaterThan(fetches)
      expect(bar()).toBe('')

      await click(box('select-all'))
      await click(box('selection-delete'))
      await click(box('selection-delete'))
      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '29 empresas excluídas' }))
    })

    it('tells when the deletion fails', async () => {
      serve([ACME])
      post.mockRejectedValue(new Error('boom'))
      await mountPage()

      await click(box('select-row'))
      await click(box('selection-delete'))
      await click(box('selection-delete'))

      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível excluir as empresas', color: 'error' }))
      expect(bar()).toContain('1 empresa selecionada')
    })
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})
