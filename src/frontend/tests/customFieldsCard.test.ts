import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import CustomFieldsCard from '~/components/CustomFieldsCard.vue'
import { formatMoney } from '~/utils/format'
import type { CustomField, FieldGroup } from '~/utils/customFields'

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
const GROUPS: FieldGroup[] = [
  { id: 1, entity: 'person', name: 'Perfil', position: 0 },
  { id: 2, entity: 'person', name: 'Extras', position: 1 }
]
const VALUES = { role: 'Diretora', income: '1500.00', birthday: '1990-05-17', buddy: 3 }
const ENDPOINT = '/companies/c1/people/7'

const patch = vi.fn()
let mounted: { unmount: () => void } | undefined
let saved: ReturnType<typeof vi.fn>

async function mountCard(props: Partial<{ title: string, fields: CustomField[], values: Record<string, unknown> }> = {}) {
  saved = vi.fn()
  const wrapper = await mountSuspended(
    defineComponent(() => () => h(UApp, null, () => h(CustomFieldsCard, {
      fields: FIELDS, groups: GROUPS, values: VALUES, endpoint: ENDPOINT, ...props, onSaved: saved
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

describe('custom fields card', () => {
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

  it('titles the card Detalhes unless told otherwise', async () => {
    await mountCard()
    expect(document.querySelector('h3')!.textContent?.trim()).toBe('Detalhes')
    mounted?.unmount()
    await mountCard({ title: 'Pessoa · Ana' })
    expect(document.querySelector('h3')!.textContent?.trim()).toBe('Pessoa · Ana')
  })

  it('has the ungrouped fields in the first section and one section per group with counters', async () => {
    await mountCard()
    expect(all('sidebar-toggle').map(g => g.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['Detalhes', 'Perfil3/4', 'Extras0/1'])
    expect(rows()).toEqual(['CargoDiretora', `Renda${formatMoney('1500.00').replace(/\s/g, ' ')}`, 'Nascimento17/05/1990', 'PadrinhoBia'])
    expect(all('fields-group')).toHaveLength(2)
  })

  it('has no section for a group without fields, nor for no ungrouped ones', async () => {
    await mountCard({ fields: FIELDS.filter(f => f.group_id === 2) })
    expect(all('sidebar-toggle').map(g => g.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['Extras0/1'])
  })

  it('says so when nothing is filled', async () => {
    await mountCard({ values: {} })
    expect(all('fields-empty')).toHaveLength(3)
    expect(rows()).toEqual([])
  })

  it('saves from a section and reports it', async () => {
    await mountCard()
    await click(rowOf('Cargo').querySelector<HTMLElement>('[data-testid="field-edit-one"]')!)
    await type(rowOf('Cargo').querySelector('input')!, 'Gerente')
    await click(one('field-save-one'))
    expect(patch).toHaveBeenCalledWith(ENDPOINT, { method: 'PATCH', body: { custom_fields: { role: 'Gerente' } } })
    expect(saved).toHaveBeenCalledOnce()
  })
})
