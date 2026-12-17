import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import CorporationSection, { type DealCorporation } from '~/components/CorporationSection.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const CORPORATION: DealCorporation = {
  id: 4,
  name: 'Acme SA',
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
  tags: [{ id: 1, name: 'Quente', color: '#ef4444' }],
  phones: [{ number: '+551133334444', type: 'work', is_primary: true }],
  emails: [{ email: 'contato@acme.com', type: 'work', is_primary: true }]
}
const EMPTY: Partial<DealCorporation> = {
  cnpj: '', website: '', segment: '', zip_code: '', street: '', number: '', complement: '', neighborhood: '', city: '', state: '',
  owner_id: null, owner_name: null, tags: [], phones: [], emails: []
}
const ALL_ROWS = ['Nome', 'CNPJ', 'Site', 'Segmento', 'Telefones', 'E-mails', 'Endereço', 'Responsável', 'Etiquetas']

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })
const write = vi.fn()
let saved: ReturnType<typeof vi.fn>

async function mountSection(corporation: Partial<DealCorporation> = {}) {
  saved = vi.fn()
  const wrapper = await mountSuspended(
    defineComponent(() => () => h(UApp, null, () => h(CorporationSection, { corporation: { ...CORPORATION, ...corporation }, onSaved: saved }))),
    { attachTo: document.body }
  )
  await flushPromises()
  return wrapper
}

const all = (testid: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)]
const one = (testid: string) => all(testid)[0]!
const labels = () => all('field-row').map(r => r.querySelector('dt')!.textContent!.trim())
const rowOf = (label: string) => all('field-row').find(r => r.querySelector('dt')!.textContent?.trim() === label)!
const input = (label: string) => document.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!
const editOne = (label: string) => click(rowOf(label).querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
async function click(el: HTMLElement) {
  el.click()
  await flushPromises()
}
async function type(el: HTMLElement, value: string) {
  (el as HTMLInputElement).value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('corporation section', () => {
  beforeEach(() => {
    request.mockReset()
    write.mockReset()
    write.mockResolvedValue({})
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

  it('shows the filled rows with links, the address in one value and chips', async () => {
    await mountSection()
    expect(labels()).toEqual(ALL_ROWS)
    expect(rowOf('Nome').querySelector('a')!.getAttribute('href')).toBe('/corporations/4')
    expect(rowOf('CNPJ').textContent).toContain('11.222.333/0001-81')
    const site = rowOf('Site').querySelector('a')!
    expect([site.getAttribute('href'), site.getAttribute('target')]).toEqual(['https://acme.com.br', '_blank'])
    expect(rowOf('Telefones').querySelector('a')!.getAttribute('href')).toBe('tel:+551133334444')
    expect(rowOf('E-mails').querySelector('a')!.getAttribute('href')).toBe('mailto:contato@acme.com')
    expect(rowOf('Endereço').textContent).toContain('Av. Paulista, 1000 - sala 5 · Bela Vista · São Paulo/SP · 01310-100')
    expect(rowOf('Etiquetas').textContent).toContain('Quente')
  })

  it('hides the empty rows until the filter is on', async () => {
    await mountSection(EMPTY)
    expect(labels()).toEqual(['Nome'])
    await click(one('fields-toggle-empty'))
    expect(labels()).toEqual(ALL_ROWS)
  })

  it('edits one row and sends only its key', async () => {
    await mountSection()
    await editOne('CNPJ')
    await type(input('CNPJ'), '11.444.777/0001-61')
    await click(one('field-save-one'))
    expect(write).toHaveBeenCalledWith('/companies/c1/corporations/4', { method: 'PATCH', body: { cnpj: '11.444.777/0001-61' } })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('edits the address as its fields and sends only the changed ones', async () => {
    await mountSection()
    await editOne('Endereço')
    expect(input('CEP').value).toBe('01310-100')
    await type(input('Cidade'), 'Campinas')
    await type(input('CEP'), '13010-111')
    await click(one('field-save-one'))
    expect(write).toHaveBeenCalledWith('/companies/c1/corporations/4', { method: 'PATCH', body: { zip_code: '13010-111', city: 'Campinas' } })
  })

  it('edits everything at once and sends only the changed keys, lists included', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    expect(all('field-edit-one')).toHaveLength(0)
    await type(input('Segmento'), ' Varejo ')
    await click(rowOf('Telefones').querySelector<HTMLElement>('[data-testid="add-phones"]')!)
    await type(rowOf('Telefones').querySelectorAll('input')[1]!, '(11) 98765-4321')
    await click(one('fields-save'))
    expect(write).toHaveBeenCalledWith('/companies/c1/corporations/4', {
      method: 'PATCH',
      body: {
        segment: 'Varejo',
        phones: [
          { number: '(11) 3333-4444', type: 'work', is_primary: true },
          { number: '(11) 98765-4321', type: 'mobile', is_primary: false }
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
    expect(saved).not.toHaveBeenCalled()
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
  })

  it('blocks an invalid CEP and a blank name', async () => {
    await mountSection()
    await editOne('Endereço')
    await type(input('CEP'), '0131')
    await click(one('field-save-one'))
    expect(one('section-error').textContent).toContain('CEP inválido, ex.: 01310-100.')
    await click(one('field-cancel-one'))
    await editOne('Nome')
    await type(input('Nome'), ' ')
    await click(one('field-save-one'))
    expect(one('section-error').textContent).toContain('Informe o nome.')
    expect(write).not.toHaveBeenCalled()
  })

  it('starts the address editor from the saved state', async () => {
    await mountSection()
    await editOne('Endereço')
    const state = document.querySelector<HTMLElement>('button[aria-label="UF"]')!
    expect(state.textContent).toContain('SP')
  })

  it('shows the API error and stays editing', async () => {
    write.mockRejectedValue({ status: 422, data: { detail: 'CNPJ inválido.' } })
    await mountSection()
    await editOne('CNPJ')
    await type(input('CNPJ'), '111')
    await click(one('field-save-one'))
    expect(one('section-error').textContent).toContain('CNPJ inválido.')
    expect(all('field-save-one')).toHaveLength(1)
    expect(saved).not.toHaveBeenCalled()
  })
})
