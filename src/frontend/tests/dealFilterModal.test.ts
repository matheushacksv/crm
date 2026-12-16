import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp, USelect } from '#components'
import DealFilterModal from '~/components/DealFilterModal.vue'
import FilterConditionRow from '~/components/FilterConditionRow.vue'

enableAutoUnmount(afterEach)

const { request } = vi.hoisted(() => ({ request: vi.fn() }))
mockNuxtImport('useApi', () => () => ({ request }))

const MEMBERS = [{ user_id: 3, email: 'ana@acme.com', name: 'Ana' }]
const STAGES = [{ value: 1, label: 'Vendas · Qualificação' }]
const TAGS = [{ id: 5, name: 'Quente', entity: 'deal' }, { id: 6, name: 'VIP', entity: 'person' }]

const SAVED = {
  id: 9,
  name: 'Grandes contas',
  visibility: 'company' as const,
  conditions: { all: [{ entity: 'deal' as const, field: 'value', operator: 'gt', value: 10000 }], any: [] },
  owner_id: 3,
  owner_name: 'Ana'
}

async function mountModal(filter: typeof SAVED | null = null) {
  const events: Record<string, unknown[][]> = { saved: [], deleted: [], open: [] }
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealFilterModal, {
    open: true,
    filter,
    members: MEMBERS,
    stages: STAGES,
    scope: 'list',
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args),
    'onSaved': (...args: unknown[]) => events.saved!.push(args),
    'onDeleted': (...args: unknown[]) => events.deleted!.push(args)
  }))))
  await flushPromises()
  return { wrapper, events }
}

type Wrapper = Awaited<ReturnType<typeof mountModal>>['wrapper']

const rows = (wrapper: Wrapper) => wrapper.findAllComponents(FilterConditionRow)
const conditionOf = (wrapper: Wrapper, index = 0) => rows(wrapper)[index]!.props('modelValue')

/** Picks a value in one of a row's selects (entity, field, operator) or its value select. */
async function choose(wrapper: Wrapper, testid: string, value: unknown, index = 0) {
  const select = rows(wrapper)[index]!.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === testid || (testid === 'value' && s.vm.$attrs['aria-label'] === 'Valor'))!
  select.vm.$emit('update:modelValue', value)
  await flushPromises()
}

const button = (testid: string) => document.querySelector<HTMLButtonElement>(`[data-testid="${testid}"]`)!

async function type(testid: string, value: string) {
  const input = document.querySelector<HTMLInputElement>(`[data-testid="${testid}"] input, input[data-testid="${testid}"]`)!
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('custom filter modal', () => {
  beforeEach(() => {
    request.mockReset()
    request.mockImplementation(async (url: string, opts?: { method?: string, body?: object }) => {
      if (url.endsWith('/tags')) return { count: 2, next: null, previous: null, results: TAGS }
      if (opts?.method === 'DELETE') return null
      if (opts?.method) return { ...SAVED, ...opts.body, id: opts.method === 'POST' ? 12 : 9 }
      throw new Error(`unexpected ${url}`)
    })
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    useState('auth-user').value = { id: 3, email: 'ana@acme.com', name: 'Ana', joined_at: '' }
  })

  it('starts a new filter with one "status is open" condition', async () => {
    const { wrapper } = await mountModal()

    expect(conditionOf(wrapper)).toEqual({ entity: 'deal', field: 'status', operator: 'is', value: 'open' })
    expect(document.body.textContent).toContain('Criar filtro personalizado')
    expect(button('filter-delete')).toBeNull()
  })

  it('builds conditions: entity resets the field, the field resets the operator', async () => {
    const { wrapper } = await mountModal()

    await choose(wrapper, 'condition-entity', 'person')
    expect(conditionOf(wrapper)).toEqual({ entity: 'person', field: 'name', operator: 'is', value: null })

    await choose(wrapper, 'condition-field', 'tags')
    expect(conditionOf(wrapper)).toMatchObject({ field: 'tags', operator: 'has' })
    // Only the person tags are offered.
    const values = rows(wrapper)[0]!.findAllComponents(USelect).find(s => s.vm.$attrs['aria-label'] === 'Valor')!
    expect(values.props('items')).toEqual([{ value: 6, label: 'VIP' }])
  })

  it('keeps the value between operators of the same shape and resets it otherwise', async () => {
    const { wrapper } = await mountModal()
    await choose(wrapper, 'condition-field', 'owner')
    await choose(wrapper, 'value', 'me')

    await choose(wrapper, 'condition-operator', 'is_not')
    expect(conditionOf(wrapper).value).toBe('me')
    await choose(wrapper, 'condition-operator', 'is_any_of')
    expect(conditionOf(wrapper).value).toEqual([])
    await choose(wrapper, 'condition-operator', 'is_empty')
    expect(conditionOf(wrapper).value).toBeUndefined()
  })

  it('creates the filter with its "all" and "any" blocks and who sees it', async () => {
    const { wrapper, events } = await mountModal()
    button('filter-save').click()
    await flushPromises()
    expect(button('filter-error').textContent).toContain('Dê um nome ao filtro.')

    await type('filter-name', ' Minhas grandes ')
    button('add-any').click()
    await flushPromises()
    await choose(wrapper, 'condition-field', 'value', 1)
    button('filter-save').click()
    await flushPromises()
    expect(button('filter-error').textContent).toContain('Preencha o valor de cada condição.')

    const value = rows(wrapper)[1]!.find('input[aria-label="Valor"]').element as HTMLInputElement
    value.value = '5000'
    value.dispatchEvent(new Event('input'))
    await flushPromises()
    wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'filter-visibility')!.vm.$emit('update:modelValue', 'company')
    await flushPromises()
    button('filter-save').click()
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/filters', {
      method: 'POST',
      body: {
        name: 'Minhas grandes',
        visibility: 'company',
        scope: 'list',
        conditions: {
          all: [{ entity: 'deal', field: 'status', operator: 'is', value: 'open' }],
          any: [{ entity: 'deal', field: 'value', operator: 'eq', value: 5000 }]
        }
      }
    })
    expect(events.saved![0]![0]).toMatchObject({ id: 12 })
    expect(events.open).toEqual([[false]])
  })

  it('needs at least one condition', async () => {
    const { wrapper } = await mountModal()
    await type('filter-name', 'Vazio')
    rows(wrapper)[0]!.find('[data-testid="condition-remove"]').trigger('click')
    await flushPromises()

    button('filter-save').click()
    await flushPromises()

    expect(button('filter-error').textContent).toContain('Adicione pelo menos uma condição.')
  })

  it('edits a saved filter; someone else\'s is edited without changing who sees it', async () => {
    useState('auth-user').value = { id: 1, email: 'chefe@acme.com', name: 'Chefe', joined_at: '' }
    const { wrapper } = await mountModal(SAVED)
    expect(conditionOf(wrapper)).toEqual(SAVED.conditions.all[0])
    expect(button('filter-visibility')).toBeNull()

    await type('filter-name', 'Contas enormes')
    button('filter-save').click()
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/filters/9', {
      method: 'PATCH',
      body: { name: 'Contas enormes', conditions: SAVED.conditions }
    })
  })

  it('deletes after a confirmation', async () => {
    const { events } = await mountModal(SAVED)

    button('filter-delete').click()
    await flushPromises()
    expect(request).not.toHaveBeenCalledWith('/companies/c1/filters/9', { method: 'DELETE' })
    button('filter-delete').click()
    await flushPromises()

    expect(request).toHaveBeenCalledWith('/companies/c1/filters/9', { method: 'DELETE' })
    expect(events.deleted).toEqual([[9]])
  })

  it('shows what the server refused', async () => {
    request.mockImplementation(async (url: string, opts?: { method?: string }) => {
      if (url.endsWith('/tags')) throw new Error('offline')
      if (opts?.method) throw Object.assign(new Error('422'), { status: 422, data: { detail: 'Invalid value for deal.value: expected a number.' } })
    })
    const { wrapper } = await mountModal(SAVED)
    expect(rows(wrapper)).toHaveLength(1)

    button('filter-save').click()
    await flushPromises()
    expect(button('filter-error').textContent).toContain('Invalid value for deal.value')

    button('filter-delete').click()
    await flushPromises()
    button('filter-delete').click()
    await flushPromises()
    expect(button('filter-error')).not.toBeNull()
  })
})
