import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import ContactPicker from '~/components/ContactPicker.vue'
import PersonEditModal, { type EditablePerson } from '~/components/PersonEditModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const PERSON: EditablePerson = {
  id: 7,
  name: 'Marina Souza',
  cpf: '52998224725',
  owner_id: 3,
  corporation_id: 4,
  corporation_name: 'Acme Ltda',
  tags: [{ id: 1 }],
  phones: [
    { number: '+5511987654321', type: 'mobile', is_primary: true },
    { number: '+551133334444', type: 'work', is_primary: false }
  ],
  emails: [{ email: 'marina@acme.com', type: 'work', is_primary: true }]
}

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

function mockApi(write: (url: string, opts: { method: string, body?: unknown }) => unknown = () => ({ id: 9 })) {
  request.mockImplementation(async (url: string, opts?: { method?: string, body?: unknown }) => {
    if (opts?.method) return write(url, opts as { method: string, body?: unknown })
    if (url === '/companies/c1/members') return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url === '/companies/c1/tags') return page([{ id: 1, name: 'VIP', color: '#FF0000' }])
    if (url === '/companies/c1/corporations') return page([])
    throw new Error(`unexpected ${url}`)
  })
}

async function mountModal(person = PERSON) {
  const events: Record<string, unknown[][]> = { saved: [], open: [] }
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(PersonEditModal, {
    'open': true,
    person,
    'onSaved': (...args: unknown[]) => events.saved!.push(args),
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args)
  }))), { attachTo: document.body })
  await flushPromises()
  return { wrapper, events }
}

function inputs(label: string) {
  return [...document.querySelectorAll<HTMLInputElement>(`input[aria-label="${label}"]`)]
}

async function setValue(el: HTMLInputElement, value: string) {
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function click(selector: string, index = 0) {
  document.querySelectorAll<HTMLButtonElement>(selector)[index]!.click()
  await flushPromises()
}

async function submit() {
  document.querySelector('#person-edit-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

function writes() {
  return request.mock.calls.filter(([, opts]) => opts?.method)
}

describe('person edit modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('saves the person as it is', async () => {
    mockApi()
    const { events } = await mountModal()

    expect(inputs('Telefone').map(i => i.value)).toEqual(['(11) 98765-4321', '(11) 3333-4444'])
    await submit()

    expect(writes()).toEqual([['/companies/c1/people/7', {
      method: 'PATCH',
      body: {
        name: 'Marina Souza',
        cpf: '529.982.247-25',
        owner_id: 3,
        corporation_id: 4,
        tag_ids: [1],
        phones: [
          { number: '(11) 98765-4321', type: 'mobile', is_primary: true },
          { number: '(11) 3333-4444', type: 'work', is_primary: false }
        ],
        emails: [{ email: 'marina@acme.com', type: 'work', is_primary: true }]
      }
    }]])
    expect(events.saved).toHaveLength(1)
    expect(events.open).toEqual([[false]])
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Pessoa atualizada' }))
  })

  it('edits, removes, adds and picks the primary contact', async () => {
    mockApi()
    await mountModal()

    await click('[data-testid="make-primary"]', 1) // the landline becomes primary
    await click('button[aria-label="Remover telefone"]', 0)
    await click('[data-testid="add-emails"]')
    await setValue(inputs('E-mail')[1]!, ' marina@gmail.com ')
    await setValue(inputs('Telefone')[0]!, '(11) 3333-5555')
    await submit()

    const body = writes()[0]![1].body
    expect(body.phones).toEqual([{ number: '(11) 3333-5555', type: 'work', is_primary: true }])
    expect(body.emails).toEqual([
      { email: 'marina@acme.com', type: 'work', is_primary: true },
      { email: 'marina@gmail.com', type: 'work', is_primary: false }
    ])
  })

  it('drops blank rows and clears the owner and corporation', async () => {
    mockApi()
    await mountModal({ ...PERSON, owner_id: null, phones: [] })

    await click('[data-testid="add-phones"]')
    await click('button[aria-label="Remover empresa"]')
    await submit()

    expect(writes()[0]![1].body).toMatchObject({ owner_id: null, corporation_id: null, phones: [] })
  })

  it('creates a new corporation before saving the person', async () => {
    mockApi((url) => (url.endsWith('/corporations') ? { id: 12, name: 'Nova', phones: [], emails: [] } : PERSON))
    const { wrapper } = await mountModal()

    wrapper.findComponent(ContactPicker).vm.$emit('update:modelValue', { id: null, name: 'Nova', phones: [], emails: [] })
    await flushPromises()
    await submit()

    expect(writes()).toEqual([
      ['/companies/c1/corporations', { method: 'POST', body: { name: 'Nova' } }],
      ['/companies/c1/people/7', expect.objectContaining({ body: expect.objectContaining({ corporation_id: 12 }) })]
    ])
  })

  it('checks the name, phones and e-mails', async () => {
    mockApi()
    await mountModal()

    await setValue(document.querySelector<HTMLInputElement>('#person-edit-form input')!, ' ')
    await setValue(inputs('Telefone')[0]!, '123')
    await setValue(inputs('E-mail')[0]!, 'marina@')
    await submit()

    for (const message of ['Informe o nome.', 'Telefone inválido', 'E-mail inválido']) {
      expect(document.body.textContent).toContain(message)
    }
    expect(writes()).toEqual([])
  })

  it('shows the API error and stays open', async () => {
    mockApi(() => {
      throw new Error('boom')
    })
    const { events } = await mountModal()

    await submit()

    expect(document.querySelector('[data-testid="person-edit-error"]')).not.toBeNull()
    expect(events.open).toEqual([])
  })
})
