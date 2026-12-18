import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import ContactPicker from '~/components/ContactPicker.vue'
import DealStandardSection from '~/components/DealStandardSection.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const DEAL = {
  id: 5,
  value: '15000.50',
  status: 'open' as const,
  lost_reason: '',
  lost_reason_detail: '',
  lost_note: '',
  person_id: 7,
  person_name: 'Wagner Vinicius',
  corporation_id: 4,
  corporation_name: 'Acme SA',
  owner_id: 3,
  owner_name: 'Bia',
  tags: [{ id: 1, name: 'Quente', color: '#ef4444' }],
  created_at: '2026-12-10T12:00:00Z'
}

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })
const write = vi.fn()
let saved: ReturnType<typeof vi.fn>

async function mountSection(deal: Partial<typeof DEAL> = {}, editValue = false, extra: Record<string, unknown> = {}) {
  saved = vi.fn()
  const wrapper = await mountSuspended(
    defineComponent(() => () => h(UApp, null, () => h(DealStandardSection, {
      deal: { ...DEAL, ...deal }, pipelineName: 'Vendas', stageName: 'Proposta', editValue, ...extra, onSaved: saved
    }))),
    { attachTo: document.body }
  )
  await flushPromises()
  return wrapper
}

const all = (testid: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)]
const one = (testid: string) => all(testid)[0]!
const rows = () => all('field-row').map(r => r.textContent?.replace(/\s+/g, ' ').trim())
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

describe('deal standard section', () => {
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

  it('shows the filled rows with links and chips, then the read-only ones', async () => {
    await mountSection()
    expect(all('field-row').map(r => r.querySelector('dt')!.textContent!.trim())).toEqual(['Valor', 'Pessoa', 'Empresa', 'Responsável', 'Etiquetas', 'Etapa', 'Status', 'Criado em'])
    expect(rowOf('Etapa').textContent).toContain('Vendas · Proposta')
    expect(rowOf('Status').textContent).toContain('Aberto')
    expect(rowOf('Criado em').textContent).toContain('10/12/2026')
    expect(rowOf('Pessoa').querySelector('a')!.getAttribute('href')).toBe('/people/7')
    expect(rowOf('Empresa').querySelector('a')!.getAttribute('href')).toBe('/corporations/4')
    expect(rowOf('Etiquetas').textContent).toContain('Quente')
  })

  it('shows why a lost deal was lost', async () => {
    await mountSection({ status: 'lost', lost_reason: 'Preço', lost_note: 'Achou caro' })
    expect(rows()).toEqual(expect.arrayContaining(['Motivo da perdaPreço', 'Observação da perdaAchou caro']))
  })

  it('shows the typed detail of the Outro reason', async () => {
    await mountSection({ status: 'lost', lost_reason: 'Outro', lost_reason_detail: 'Não quis comprar' })
    expect(rows()).toContain('Motivo da perdaOutro · Não quis comprar')
  })

  it('hides the empty rows until the filter is on', async () => {
    await mountSection({ corporation_id: null, corporation_name: null, owner_id: null, owner_name: null, tags: [] })
    expect(rows().join('|')).not.toMatch(/Empresa|Responsável|Etiquetas/)
    await click(one('fields-toggle-empty'))
    expect(rows().join('|')).toMatch(/Empresa.*Responsável.*Etiquetas/)
  })

  it('has a pencil only on the editable rows', async () => {
    await mountSection()
    expect(all('field-edit-one').map(b => b.getAttribute('aria-label'))).toEqual([
      'Editar Valor', 'Editar Pessoa', 'Editar Empresa', 'Editar Responsável', 'Editar Etiquetas'
    ])
  })

  it('edits one row and sends only its key', async () => {
    await mountSection()
    await click(one('field-edit-one'))
    expect(all('field-save-one')).toHaveLength(1)
    await type(rowOf('Valor').querySelector('input')!, '2.500,75')
    await click(one('field-save-one'))
    expect(write).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { value: '2500.75' } })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('does not save an invalid value', async () => {
    await mountSection()
    await click(one('field-edit-one'))
    await type(rowOf('Valor').querySelector('input')!, 'abc')
    await click(one('field-save-one'))
    expect(document.body.textContent).toContain('Informe um valor válido, ex.: 2.500,75.')
    expect(write).not.toHaveBeenCalled()
  })

  it('cancels an inline edit without saving', async () => {
    await mountSection()
    await click(one('field-edit-one'))
    await click(one('field-cancel-one'))
    expect(all('field-save-one')).toHaveLength(0)
    expect(write).not.toHaveBeenCalled()
  })

  it('opens the Valor editor when asked to', async () => {
    await mountSection({}, true)
    expect(rowOf('Valor').querySelector('input')!.value).toBe('15.000,50')
    expect(all('field-save-one')).toHaveLength(1)
  })

  it('edits everything at once and sends only the changed keys', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    expect(all('field-edit-one')).toHaveLength(0)
    await type(rowOf('Valor').querySelector('input')!, '1')
    await click(one('clear-corporation'))
    await click(one('fields-save'))
    expect(write).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { value: '1', corporation_id: null } })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('does not call the API when edit-all changed nothing', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    await click(one('fields-save'))
    expect(write).not.toHaveBeenCalled()
    expect(all('fields-save')).toHaveLength(0)
  })

  it('creates a new person before patching the deal', async () => {
    write.mockImplementation(async (url: string) => (url.endsWith('/people') ? { id: 12 } : {}))
    const wrapper = await mountSection()
    await click(rowOf('Pessoa').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    wrapper.findAllComponents(ContactPicker)[0]!.vm.$emit('update:modelValue', { id: null, name: 'Wagner Vinicius', phones: [], emails: [] })
    await flushPromises()
    await click(one('field-save-one'))
    expect(write.mock.calls).toEqual([
      ['/companies/c1/people', { method: 'POST', body: { name: 'Wagner Vinicius' } }],
      ['/companies/c1/deals/5', { method: 'PATCH', body: { person_id: 12 } }]
    ])
  })

  it('never offers to clear the person, and clears the corporation only with a person', async () => {
    await mountSection()
    await click(one('fields-edit-all'))
    expect(rowOf('Pessoa').querySelector('[aria-label^="Remover"]')).toBeNull()
    expect(all('clear-corporation')).toHaveLength(1)
    document.body.innerHTML = ''
    await mountSection({ person_id: null, person_name: null })
    await click(one('fields-edit-all'))
    expect(all('clear-corporation')).toHaveLength(0)
  })

  it('shows the API error and stays editing', async () => {
    write.mockRejectedValue({ status: 422, data: { detail: 'Informe uma pessoa ou uma empresa.' } })
    await mountSection()
    await click(one('fields-edit-all'))
    await click(one('clear-corporation'))
    await click(one('fields-save'))
    expect(one('section-error').textContent).toContain('Informe uma pessoa ou uma empresa.')
    expect(all('fields-save')).toHaveLength(1)
    expect(saved).not.toHaveBeenCalled()
  })

  it('embedded with keys: only those rows, empty ones too, no read-only rows, required ones marked', async () => {
    await mountSection({ owner_id: null, owner_name: null }, false, { keys: ['value', 'owner'], requiredKeys: ['owner'], requiredFor: 'Fechamento' })
    expect(all('field-row').map(r => r.querySelector('dt')!.textContent!.trim())).toEqual(['Valor', 'Responsável *'])
    expect(all('sidebar-toggle')).toHaveLength(0)
    expect(one('required-mark').getAttribute('title')).toBe('Obrigatório para entrar em Fechamento')
    await click(rowOf('Valor').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    expect(all('field-save-one')).toHaveLength(1)
  })
})
