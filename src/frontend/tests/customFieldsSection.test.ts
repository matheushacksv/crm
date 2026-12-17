import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import CustomFieldsSection from '~/components/CustomFieldsSection.vue'
import { formatMoney } from '~/utils/format'
import type { CustomField } from '~/utils/customFields'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const f = (id: number, key: string, name: string, field_type: CustomField['field_type'], group_id: number | null, extra = {}) =>
  ({ id, entity: 'person', key, name, field_type, position: id, group_id, options: [], ...extra }) as CustomField

const FIELDS = [
  f(1, 'role', 'Cargo', 'text', null),
  f(2, 'notes', 'Observações', 'long_text', null),
  f(3, 'income', 'Renda', 'money', 1),
  f(4, 'birthday', 'Nascimento', 'date', 1),
  f(5, 'newsletter', 'Newsletter', 'boolean', 1),
  f(6, 'buddy', 'Padrinho', 'user', 1),
  f(7, 'source', 'Origem', 'single_option', 2, { options: [{ id: 1, label: 'Site' }] })
]
const VALUES = { role: 'Diretora', income: '1500.00', birthday: '1990-05-17', buddy: 3 }
const ENDPOINT = '/companies/c1/people/7'

const patch = vi.fn()
let mounted: { unmount: () => void } | undefined
let saved: ReturnType<typeof vi.fn>

async function mountCard(props: Partial<{ fields: CustomField[], values: Record<string, unknown>, counter: boolean, bare: boolean, requiredKeys: string[], requiredFor: string }> = {}) {
  saved = vi.fn()
  const wrapper = await mountSuspended(
    defineComponent(() => () => h(UApp, null, () => h(CustomFieldsSection, {
      title: 'Perfil', fields: FIELDS, values: VALUES, endpoint: ENDPOINT, ...props, onSaved: saved
    }))),
    { attachTo: document.body }
  )
  mounted = wrapper
  await flushPromises()
}

const all = (testid: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)]
const one = (testid: string) => all(testid)[0]!
const rows = () => all('field-row').map(r => r.textContent?.replace(/\s+/g, ' ').trim())
async function click(el: HTMLElement) {
  el.click()
  await flushPromises()
}
async function type(el: HTMLElement, value: string) {
  (el as HTMLInputElement).value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}
const rowOf = (name: string) => all('field-row').find(r => r.textContent?.includes(name))!

describe('custom fields section', () => {
  beforeEach(() => {
    request.mockReset()
    patch.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    request.mockImplementation(async (url: string, opts?: { method?: string }) => {
      if (opts?.method) return patch(url, opts)
      return { count: 1, next: null, previous: null, results: [{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }] }
    })
  })

  afterEach(() => {
    mounted?.unmount()
    mounted = undefined
    document.body.innerHTML = ''
  })

  it('shows only the filled fields, formatted, and counts them next to the title', async () => {
    await mountCard({ counter: true })
    expect(rows()).toEqual(['CargoDiretora', `Renda${formatMoney('1500.00').replace(/\s/g, ' ')}`, 'Nascimento17/05/1990', 'PadrinhoBia'])
    expect(one('sidebar-toggle').textContent?.replace(/\s+/g, ' ').trim()).toBe('Perfil4/7')
  })

  it('shows the empty fields with the toggle, and folds from the title', async () => {
    await mountCard()
    expect(one('sidebar-toggle').textContent).not.toMatch(/\d\/\d/)
    await click(one('fields-toggle-empty'))
    expect(rows()).toHaveLength(7)
    expect(one('fields-toggle-empty').getAttribute('aria-pressed')).toBe('true')
    await click(one('sidebar-toggle'))
    expect(one('sidebar-toggle').getAttribute('aria-expanded')).toBe('false')
  })

  it('points to the field settings when the section has no fields', async () => {
    await mountCard({ fields: [] })
    expect(one('fields-none').textContent).toContain('Nenhum campo personalizado.')
    expect(one('fields-none').querySelector('a')!.getAttribute('href')).toBe('/settings/fields')
    expect(all('fields-edit-all')).toHaveLength(0)
  })

  it('says so when nothing is filled', async () => {
    await mountCard({ values: {} })
    expect(one('fields-empty').textContent).toContain('Nenhum campo preenchido.')
    expect(rows()).toEqual([])
  })

  it('edits one field inline and sends only that key', async () => {
    await mountCard()
    await click(rowOf('Cargo').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await type(rowOf('Cargo').querySelector('input')!, 'Gerente')
    await click(one('field-save-one'))
    expect(patch).toHaveBeenCalledWith(ENDPOINT, { method: 'PATCH', body: { custom_fields: { role: 'Gerente' } } })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('cancels an inline edit without saving', async () => {
    await mountCard()
    await click(rowOf('Cargo').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await click(one('field-cancel-one'))
    expect(all('field-save-one')).toHaveLength(0)
    expect(patch).not.toHaveBeenCalled()
  })

  it('edits everything at once and sends only the changed keys, null for a cleared one', async () => {
    await mountCard()
    await click(one('fields-edit-all'))
    expect(rows()).toHaveLength(7)
    await type(rowOf('Cargo').querySelector('input')!, '')
    await type(rowOf('Renda').querySelector('input')!, '2.500,5')
    await click(one('fields-save'))
    expect(patch).toHaveBeenCalledWith(ENDPOINT, { method: 'PATCH', body: { custom_fields: { role: null, income: '2500.5' } } })
    expect(saved).toHaveBeenCalledOnce()
  })

  it('does not call the API when edit-all changed nothing, and cancel discards', async () => {
    await mountCard()
    await click(one('fields-edit-all'))
    await click(one('fields-save'))
    expect(patch).not.toHaveBeenCalled()
    await click(one('fields-edit-all'))
    await type(rowOf('Cargo').querySelector('input')!, 'X')
    await click(one('fields-cancel'))
    expect(patch).not.toHaveBeenCalled()
    expect(rows()[0]).toBe('CargoDiretora')
  })

  it('shows the API error and stays in edit mode', async () => {
    patch.mockRejectedValue({ status: 422, data: { detail: 'Renda inválida' } })
    await mountCard()
    await click(rowOf('Cargo').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await click(one('field-save-one'))
    expect(document.body.textContent).toContain('Renda inválida')
    expect(saved).not.toHaveBeenCalled()
    expect(all('field-save-one')).toHaveLength(1)
  })

  it('bare: just the rows, empty ones too, required ones marked', async () => {
    await mountCard({ bare: true, requiredKeys: ['notes'], requiredFor: 'Fechamento' })
    expect(rows()).toEqual(['CargoDiretora', 'Observações *—', `Renda${formatMoney('1500.00').replace(/\s/g, ' ')}`, 'Nascimento17/05/1990', 'Newsletter—', 'PadrinhoBia', 'Origem—'])
    expect(all('sidebar-toggle')).toHaveLength(0)
    expect(one('required-mark').getAttribute('title')).toBe('Obrigatório para entrar em Fechamento')
  })
})
