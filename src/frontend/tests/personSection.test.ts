import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import ContactPicker from '~/components/ContactPicker.vue'
import PersonSection, { type DealPerson } from '~/components/PersonSection.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const PERSON: DealPerson = {
  id: 7,
  name: 'Wagner Vinicius',
  cpf: '52998224725',
  owner_id: 3,
  owner_name: 'Bia',
  corporation_id: 4,
  corporation_name: 'Acme SA',
  tags: [{ id: 1, name: 'Quente', color: '#ef4444' }],
  phones: [{ number: '+5511987654321', type: 'mobile', is_primary: true }],
  emails: [{ email: 'wagner@acme.com', type: 'work', is_primary: true }]
}

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })
const write = vi.fn()
let saved: ReturnType<typeof vi.fn>

async function mountSection(person: Partial<DealPerson> = {}) {
  saved = vi.fn()
  const wrapper = await mountSuspended(
    defineComponent(() => () => h(UApp, null, () => h(PersonSection, { person: { ...PERSON, ...person }, onSaved: saved }))),
    { attachTo: document.body }
  )
  await flushPromises()
  return wrapper
}

const all = (testid: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)]
const one = (testid: string) => all(testid)[0]!
const labels = () => all('field-row').map(r => r.querySelector('dt')!.textContent!.trim())
const rowOf = (label: string) => all('field-row').find(r => r.querySelector('dt')!.textContent?.trim() === label)!
async function click(el: HTMLElement) {
  el.click()
  await flushPromises()
}
async function type(el: HTMLElement, value: string) {
  (el as HTMLInputElement).value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('person section', () => {
  beforeEach(() => {
    request.mockReset()
    write.mockReset()
    write.mockResolvedValue({ id: 9 })
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    request.mockImplementation(async (url: string, opts?: { method?: string }) => {
      if (opts?.method) return write(url, opts)
      if (url === '/companies/c1/members') return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
      if (url === '/companies/c1/tags') return page([{ id: 1, name: 'Quente', color: '#ef4444' }])
      return page([])
    })
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('shows the filled rows with links and chips', async () => {
    await mountSection()
    expect(labels()).toEqual(['Nome', 'CPF', 'Telefones', 'E-mails', 'Empresa', 'Responsável', 'Etiquetas'])
    expect(rowOf('Nome').querySelector('a')!.getAttribute('href')).toBe('/people/7')
    expect(rowOf('CPF').textContent).toContain('529.982.247-25')
    expect(rowOf('Telefones').querySelector('a')!.getAttribute('href')).toBe('tel:+5511987654321')
    expect(rowOf('Telefones').textContent).toContain('(11) 98765-4321')
    expect(rowOf('Telefones').textContent).toContain('Celular/WhatsApp')
    expect(rowOf('E-mails').querySelector('a')!.getAttribute('href')).toBe('mailto:wagner@acme.com')
    expect(rowOf('Empresa').querySelector('a')!.getAttribute('href')).toBe('/corporations/4')
    expect(rowOf('Etiquetas').textContent).toContain('Quente')
  })

  it('hides the empty rows until the filter is on', async () => {
    await mountSection({ cpf: '', phones: [], emails: [], corporation_id: null, corporation_name: null, owner_id: null, owner_name: null, tags: [] })
    expect(labels()).toEqual(['Nome'])
    await click(one('fields-toggle-empty'))
    expect(labels()).toEqual(['Nome', 'CPF', 'Telefones', 'E-mails', 'Empresa', 'Responsável', 'Etiquetas'])
  })

  it('edits one row and sends only its key', async () => {
    await mountSection()
    await click(rowOf('CPF').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await type(rowOf('CPF').querySelector('input')!, '111.444.777-35')
    await click(one('field-save-one'))
    expect(write).toHaveBeenCalledWith('/companies/c1/people/7', { method: 'PATCH', body: { cpf: '111.444.777-35' } })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('edits everything at once and sends only the changed keys, lists included', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    expect(all('field-edit-one')).toHaveLength(0)
    await type(rowOf('Nome').querySelector('input')!, ' Wagner V. ')
    await type(rowOf('Telefones').querySelector('input')!, '(11) 3333-4444')
    await click(rowOf('E-mails').querySelector<HTMLElement>('[data-testid="add-emails"]')!)
    await type(rowOf('E-mails').querySelectorAll('input')[1]!, 'outro@acme.com')
    await click(one('fields-save'))
    expect(write).toHaveBeenCalledWith('/companies/c1/people/7', {
      method: 'PATCH',
      body: {
        name: 'Wagner V.',
        phones: [{ number: '(11) 3333-4444', type: 'mobile', is_primary: true }],
        emails: [
          { email: 'wagner@acme.com', type: 'work', is_primary: true },
          { email: 'outro@acme.com', type: 'work', is_primary: false }
        ]
      }
    })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('does not call the API when edit-all changed nothing', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    await click(one('fields-save'))
    expect(write).not.toHaveBeenCalled()
    expect(all('fields-save')).toHaveLength(0)
    expect(saved).not.toHaveBeenCalled()
  })

  it('lays the phone rows out compactly, without a second label', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    expect(rowOf('Telefones').querySelector('[data-testid="contact-row"]')!.classList).toContain('flex-wrap')
    expect(rowOf('Telefones').querySelector('dd')!.textContent).not.toContain('Telefones')
  })

  it.each([
    ['Telefones', 'abc', 'Telefone inválido'],
    ['E-mails', 'sem-arroba', 'E-mail inválido']
  ])('blocks an invalid value in %s', async (label, value, message) => {
    await mountSection()
    await click(one('fields-edit-all'))
    await type(rowOf(label).querySelector('input')!, value)
    await click(one('fields-save'))
    expect(one('section-error').textContent).toContain(message)
    expect(write).not.toHaveBeenCalled()
    expect(all('fields-save')).toHaveLength(1)
  })

  it('blocks a blank name', async () => {
    await mountSection()
    await click(rowOf('Nome').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await type(rowOf('Nome').querySelector('input')!, '  ')
    await click(one('field-save-one'))
    expect(one('section-error').textContent).toContain('Informe o nome.')
    expect(write).not.toHaveBeenCalled()
  })

  it('creates a new corporation before patching the person', async () => {
    write.mockImplementation(async (url: string) => (url.endsWith('/corporations') ? { id: 12 } : {}))
    const wrapper = await mountSection()
    await click(rowOf('Empresa').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    wrapper.findAllComponents(ContactPicker)[0]!.vm.$emit('update:modelValue', { id: null, name: 'Nova SA', phones: [], emails: [] })
    await flushPromises()
    await click(one('field-save-one'))
    expect(write.mock.calls).toEqual([
      ['/companies/c1/corporations', { method: 'POST', body: { name: 'Nova SA' } }],
      ['/companies/c1/people/7', { method: 'PATCH', body: { corporation_id: 12 } }]
    ])
  })

  it('clears the corporation', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    await click(one('clear-corporation'))
    await click(one('fields-save'))
    expect(write).toHaveBeenCalledWith('/companies/c1/people/7', { method: 'PATCH', body: { corporation_id: null } })
  })

  it('shows the API error and stays editing', async () => {
    write.mockRejectedValue({ status: 422, data: { detail: 'CPF inválido.' } })
    await mountSection()
    await click(rowOf('CPF').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await type(rowOf('CPF').querySelector('input')!, '111')
    await click(one('field-save-one'))
    expect(one('section-error').textContent).toContain('CPF inválido.')
    expect(all('field-save-one')).toHaveLength(1)
    expect(saved).not.toHaveBeenCalled()
  })
})
