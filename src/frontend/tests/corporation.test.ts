import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import CorporationPage from '~/pages/corporations/[id].vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useRoute', () => () => ({ params: { id: '4' } }))

const CORPORATION = {
  id: 4,
  name: 'Acme Ltda',
  cnpj: '11222333000181',
  website: 'acme.com.br',
  segment: 'Indústria',
  zip_code: '01310100',
  street: 'Av. Paulista',
  number: '1000',
  complement: 'sala 5',
  neighborhood: 'Bela Vista',
  city: 'São Paulo',
  state: 'SP',
  owner_id: 3,
  owner_name: 'Bia',
  tags: [{ id: 1, name: 'Cliente', color: '#00AA00' }],
  phones: [{ number: '+551133334444', type: 'work', is_primary: true }],
  emails: [],
  created_at: '2026-12-03T15:00:00Z',
  custom_fields: { sector: 'Varejo' }
}
const SECTOR = { id: 1, entity: 'corporation', key: 'sector', name: 'Setor', field_type: 'text', position: 0, group_id: null, options: [] }

const ACTIVITIES = [{
  id: 1,
  type: { id: 1, name: 'Ligação', icon: 'phone' },
  subject: 'Ligar',
  due_date: '2026-12-20',
  due_time: null,
  deal_id: 21,
  deal_name: 'Renovação',
  owner_name: 'Bia',
  done: false
}]
const DEALS = [{ id: 21, name: 'Renovação', value: '1500.00', status: 'lost', owner_name: 'Bia' }]
const PEOPLE = [
  { id: 7, name: 'Marina', phones: [{ number: '+5511987654321', type: 'mobile', is_primary: true }], emails: [{ email: 'marina@acme.com', type: 'work', is_primary: true }] },
  { id: 8, name: 'Caio', phones: [], emails: [] }
]

function page(results: unknown[]) {
  return { count: results.length, next: null, previous: null, results }
}

function serve({ people = PEOPLE, fields = [SECTOR] as unknown[] } = {}) {
  request.mockImplementation(async (url: string) => {
    if (url === '/companies/c1/corporations/4') return CORPORATION
    if (url === '/companies/c1/activities') return page(ACTIVITIES)
    if (url === '/companies/c1/deals') return page(DEALS)
    if (url === '/companies/c1/people') return page(people)
    if (url === '/companies/c1/custom-fields') return page(fields)
    if (url === '/companies/c1/custom-field-groups') return page([])
    throw new Error(`unexpected ${url}`)
  })
}

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  const wrapper = await mountSuspended(CorporationPage, { attachTo: document.body, global: { stubs: { ActivityModal: true, CorporationEditModal: true } } })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

async function openTab(label: string) {
  const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes(label))!
  tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
  await flushPromises()
}

describe('corporation page', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    clearNuxtData('corporation-4')
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('shows the corporation\'s details', async () => {
    serve()
    await mountPage()

    const details = document.querySelector('[data-testid="corporation-details"]')!.textContent!
    for (const value of [
      'Cliente', '11.222.333/0001-81', 'Indústria', 'acme.com.br', 'Bia',
      'Av. Paulista, 1000 - sala 5 · Bela Vista · São Paulo/SP · 01310-100', '03/12/2026', '(11) 3333-4444'
    ]) {
      expect(details).toContain(value)
    }
    const site = document.querySelector<HTMLAnchorElement>('[data-testid="corporation-details"] a[target="_blank"]')!
    expect(site.getAttribute('href')).toBe('https://acme.com.br')
  })

  it('loads the corporation\'s activities, deals and people', async () => {
    serve()
    await mountPage()

    const query = { corporation_id: '4', page_size: 100 }
    for (const resource of ['activities', 'deals', 'people']) {
      expect(request).toHaveBeenCalledWith(`/companies/c1/${resource}`, { query })
    }
    expect(document.querySelectorAll('[data-testid="activity-row"]')).toHaveLength(1)
  })

  it('lists the deals', async () => {
    serve()
    await mountPage()

    await openTab('Negócios')

    expect(document.querySelector('[data-testid="deal-row"]')!.textContent).toContain('Perdido')
  })

  it('lists the people, each linking to their page', async () => {
    serve()
    await mountPage()

    await openTab('Pessoas')

    const rows = [...document.querySelectorAll('[data-testid="person-row"]')]
    expect(rows.map(row => [...row.children].map(c => c.textContent?.trim()))).toEqual([
      ['Marina', 'marina@acme.com', '(11) 98765-4321'],
      ['Caio', '', '']
    ])
    expect(rows[0]!.querySelector('a')!.getAttribute('href')).toBe('/people/7')
  })

  it('says when nobody works there', async () => {
    serve({ people: [] })
    await mountPage()

    await openTab('Pessoas')

    expect(document.body.textContent).toContain('Nenhuma pessoa nesta empresa.')
  })

  it('shows the custom fields card only when the corporation has fields', async () => {
    serve()
    await mountPage()
    expect(request).toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'corporation', page_size: 100 } })
    expect(document.body.textContent).toContain('Varejo')
    mounted?.unmount()
    document.body.innerHTML = ''
    clearNuxtData('corporation-4')

    serve({ fields: [] })
    await mountPage()
    expect(document.body.textContent).not.toContain('Detalhes')
  })

  it('reloads after an activity changes', async () => {
    serve()
    const wrapper = await mountPage()
    document.querySelector<HTMLButtonElement>('[data-testid="activity-open"]')!.click()
    await flushPromises()

    request.mockClear()
    wrapper.findComponent({ name: 'ActivityModal' }).vm.$emit('saved')
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/corporations/4')
  })

  it('edits the corporation in a modal, and reloads after saving', async () => {
    serve()
    const wrapper = await mountPage()
    const modal = () => wrapper.findComponent({ name: 'CorporationEditModal' })
    expect(modal().props()).toMatchObject({ open: false, corporation: expect.objectContaining({ id: 4 }) })

    await wrapper.find('[data-testid="edit-corporation"]').trigger('click')
    expect(modal().props('open')).toBe(true)

    request.mockClear()
    modal().vm.$emit('saved')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/corporations/4')
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})
