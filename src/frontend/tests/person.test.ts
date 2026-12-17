import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PersonPage from '~/pages/people/[id].vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useRoute', () => () => ({ params: { id: '7' } }))

const PERSON = {
  id: 7,
  name: 'Marina Souza',
  cpf: '52998224725',
  owner_id: 3,
  owner_name: 'Bia',
  corporation_id: 4,
  corporation_name: 'Acme Ltda',
  tags: [{ id: 1, name: 'VIP', color: '#FF0000' }],
  phones: [{ number: '+5511987654321', type: 'mobile', is_primary: true }],
  emails: [{ email: 'marina@acme.com', type: 'work', is_primary: true }],
  created_at: '2026-12-03T15:00:00Z',
  custom_fields: { role: 'Diretora' }
}

function activity(id: number, subject: string, done: boolean) {
  return {
    id,
    type: { id: 1, name: 'Ligação', icon: 'phone' },
    subject,
    due_date: '2026-12-20',
    due_time: null,
    deal_id: 21,
    deal_name: 'Renovação',
    owner_name: 'Bia',
    done
  }
}

const DEALS = [
  { id: 21, name: 'Renovação', value: '1500.00', status: 'open', owner_name: 'Bia' },
  { id: 22, name: 'Implantação', value: '0.00', status: 'won', owner_name: null }
]

function page(results: unknown[]) {
  return { count: results.length, next: null, previous: null, results }
}

const ROLE = { id: 1, entity: 'person', key: 'role', name: 'Cargo', field_type: 'text', position: 0, group_id: null, options: [] }

function serve({ activities = [activity(1, 'Ligar', false), activity(2, 'Enviar proposta', true)], deals = DEALS, fields = [ROLE] as unknown[] } = {}) {
  request.mockImplementation(async (url: string) => {
    if (url === '/companies/c1/people/7') return PERSON
    if (url === '/companies/c1/activities') return page(activities)
    if (url === '/companies/c1/deals') return page(deals)
    if (url === '/companies/c1/custom-fields') return page(fields)
    if (url === '/companies/c1/custom-field-groups') return page([])
    throw new Error(`unexpected ${url}`)
  })
}

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  const wrapper = await mountSuspended(PersonPage, { attachTo: document.body, global: { stubs: { ActivityModal: true, PersonEditModal: true } } })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

async function openTab(label: string) {
  const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes(label))!
  tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
  await flushPromises()
}

function text(selector: string) {
  return [...document.querySelectorAll(selector)].map(el => el.textContent?.replace(/\s+/g, ' ').trim())
}

describe('person page', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    clearNuxtData('person-7')
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('shows the person\'s details', async () => {
    serve()
    await mountPage()

    const details = document.querySelector('[data-testid="person-details"]')!.textContent!
    for (const value of ['VIP', 'Acme Ltda', 'Bia', '529.982.247-25', '03/12/2026', '(11) 98765-4321', 'Celular/WhatsApp', 'marina@acme.com', 'Trabalho']) {
      expect(details).toContain(value)
    }
    expect(document.querySelector('a[href="tel:+5511987654321"]')).not.toBeNull()
    expect(document.querySelector('[data-testid="person-details"] a[href="/corporations/4"]')!.textContent?.trim()).toBe('Acme Ltda')
    expect(document.querySelector('a[href="mailto:marina@acme.com"]')).not.toBeNull()
  })

  it('loads the person\'s activities and deals', async () => {
    serve()
    await mountPage()

    const query = { person_id: '7', page_size: 100 }
    expect(request).toHaveBeenCalledWith('/companies/c1/activities', { query })
    expect(request).toHaveBeenCalledWith('/companies/c1/deals', { query })
  })

  it('lists pending then done activities with their deal', async () => {
    serve()
    await mountPage()

    expect(text('section:not([data-testid="sidebar-section"]) h3')).toEqual(['Pendentes', 'Concluídas'])
    expect([...document.querySelectorAll('[data-testid="activity-open"]')].map(b => [...b.children].map(c => c.textContent?.trim()))).toEqual([['Ligar', 'Renovação'], ['Enviar proposta', 'Renovação']])
  })

  it('opens the activity in its modal, and reloads after a change', async () => {
    serve()
    const wrapper = await mountPage()
    expect(wrapper.findComponent({ name: 'ActivityModal' }).exists()).toBe(false)

    document.querySelectorAll<HTMLButtonElement>('[data-testid="activity-open"]')[1]!.click()
    await flushPromises()

    const modal = wrapper.findComponent({ name: 'ActivityModal' })
    expect(modal.props()).toMatchObject({ open: true, dealId: 21, activity: expect.objectContaining({ id: 2 }) })

    request.mockClear()
    modal.vm.$emit('saved')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/people/7')
  })

  it('lists the deals with their value and status', async () => {
    serve()
    await mountPage()

    await openTab('Negócios')

    const cells = [...document.querySelectorAll('[data-testid="deal-row"]')].map(row => [...row.children].map(c => c.textContent?.trim()))
    expect(cells).toEqual([
      ['Renovação', 'Bia', formatMoney('1500.00'), 'Aberto'],
      ['Implantação', formatMoney('0.00'), 'Ganho']
    ])
    expect(document.querySelector('[data-testid="deal-row"] a')!.getAttribute('href')).toBe('/deals/21')
  })

  it('says when there is no history yet', async () => {
    serve({ activities: [], deals: [] })
    await mountPage()

    expect(document.body.textContent).toContain('Nenhuma atividade ainda.')
    await openTab('Negócios')
    expect(document.body.textContent).toContain('Nenhum negócio ainda.')
  })

  it('edits the person in a modal, and reloads after saving', async () => {
    serve()
    const wrapper = await mountPage()
    const modal = () => wrapper.findComponent({ name: 'PersonEditModal' })
    expect(modal().props()).toMatchObject({ open: false, person: expect.objectContaining({ id: 7 }) })

    await wrapper.find('[data-testid="edit-person"]').trigger('click')
    expect(modal().props('open')).toBe(true)

    request.mockClear()
    modal().vm.$emit('saved')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/people/7')
  })

  it('shows the custom fields card only when the person has fields', async () => {
    serve()
    await mountPage()
    expect(request).toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'person', page_size: 100 } })
    expect(document.body.textContent).toContain('Diretora')
    mounted?.unmount()
    document.body.innerHTML = ''
    clearNuxtData('person-7')

    serve({ fields: [] })
    await mountPage()
    expect(document.body.textContent).not.toContain('Detalhes')
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})
