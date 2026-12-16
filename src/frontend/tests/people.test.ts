import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import PersonBulkEditPanel from '~/components/PersonBulkEditPanel.vue'
import PeoplePage from '~/pages/people/index.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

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

const post = vi.fn()

function serve(results: unknown[], count = results.length, next: unknown[] = []) {
  request.mockImplementation(async (url: string, opts?: { method?: string, query?: { page?: number } }) => {
    if (opts?.method === 'POST') return post(url, opts)
    return { count, next: null, previous: null, results: opts?.query?.page === 2 ? next : results }
  })
}

function rows() {
  return [...document.querySelectorAll('[data-testid="people-table"] tbody tr')].map(tr =>
    [...tr.querySelectorAll('td')].map(td => td.textContent?.trim()))
}

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  // UApp provides what the selection bar's tooltip needs, as in the real app.
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(PeoplePage))), { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

describe('people list', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    post.mockReset()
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

    expect(request).toHaveBeenCalledWith('/companies/c1/people', { query: { search: undefined, page: 1, page_size: 50 } })
    expect(rows()).toEqual([
      ['', 'Ana Souza', 'Acme Ltda', formatPhone('+5511999998888'), 'ana@acme.com', 'Bia', '2'],
      ['', 'Caio', '—', '—', '—', '—', '0']
    ])
    expect(document.querySelector('[data-testid="people-table"] tbody a')!.getAttribute('href')).toBe('/people/1')
  })

  it('says when nobody is found', async () => {
    serve([])
    await mountPage()

    expect(document.body.textContent).toContain('Nenhuma pessoa encontrada.')
  })

  it('searches after the user stops typing', async () => {
    serve([ANA], 45)
    const wrapper = await mountPage()
    vi.useFakeTimers()

    await wrapper.find('input[aria-label="Buscar pessoas"]').setValue(' ana ')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/people', { query: { search: 'ana', page: 1, page_size: 50 } })
  })

  it('loads the next page from the button at the end of the list', async () => {
    serve([ANA], 2, [CAIO])
    const wrapper = await mountPage()

    await wrapper.find('[data-testid="load-more"]').trigger('click')
    await flushPromises()

    expect(request).toHaveBeenLastCalledWith('/companies/c1/people', { query: { search: undefined, page: 2, page_size: 50 } })
    expect(rows().map(r => r[1])).toEqual(['Ana Souza', 'Caio'])
    expect(wrapper.find('[data-testid="load-more"]').exists()).toBe(false)
  })

  describe('selection', () => {
    const box = (testid: string, i = 0) => document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)[i]!
    const bar = () => document.querySelector('[data-testid="selection-bar"]')?.textContent ?? ''
    async function click(el: HTMLElement) {
      el.click()
      await flushPromises()
    }

    it('deletes the picked people after a confirmation', async () => {
      serve([ANA, CAIO])
      post.mockResolvedValue({ count: 1 })
      await mountPage()

      await click(box('select-row', 1))
      expect(bar()).toContain('1 pessoa selecionada')
      await click(box('selection-delete'))
      await click(box('selection-delete'))

      expect(post).toHaveBeenCalledWith('/companies/c1/people/bulk-delete', { method: 'POST', body: { selection: { ids: [2] } } })
      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '1 pessoa excluída', color: 'success' }))
      expect(bar()).toBe('')
    })

    it('selects everyone who matches, minus the ones left out, and edits them', async () => {
      serve([ANA, CAIO], 30)
      post.mockResolvedValue({ count: 29 })
      const wrapper = await mountPage()

      await click(box('select-all'))
      await click(box('select-row'))
      expect(bar()).toContain('29 pessoas selecionadas')

      await click(box('selection-edit'))
      const panel = wrapper.findComponent(PersonBulkEditPanel)
      expect(panel.props()).toMatchObject({ open: true, count: 29, selection: { all: true, search: undefined, exclude_ids: [1] } })

      const fetches = request.mock.calls.length
      panel.vm.$emit('saved')
      await flushPromises()
      expect(request.mock.calls.length).toBeGreaterThan(fetches)
      expect(bar()).toBe('')

      await click(box('select-all'))
      await click(box('selection-delete'))
      await click(box('selection-delete'))
      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '29 pessoas excluídas' }))
    })

    it('tells when the deletion fails', async () => {
      serve([ANA])
      post.mockRejectedValue(new Error('boom'))
      await mountPage()

      await click(box('select-row'))
      await click(box('selection-delete'))
      await click(box('selection-delete'))

      expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível excluir as pessoas', color: 'error' }))
      expect(bar()).toContain('1 pessoa selecionada')
    })
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})
