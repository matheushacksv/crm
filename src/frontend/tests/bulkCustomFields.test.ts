import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import BulkCustomFields from '~/components/BulkCustomFields.vue'
import CustomFieldInput from '~/components/CustomFieldInput.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const field = (id: number, key: string, name: string, position: number) =>
  ({ id, entity: 'person', key, name, field_type: 'text', position, options: [] })
const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

let mounted: { unmount: () => void } | undefined

async function mountFields(fields: unknown[]) {
  request.mockResolvedValue(page(fields))
  const model = ref<Record<string, unknown>>({})
  const wrapper = await mountSuspended(defineComponent(() => () => h(BulkCustomFields, {
    'modelValue': model.value,
    'entity': 'person',
    'onUpdate:modelValue': (value: Record<string, unknown>) => (model.value = value)
  })), { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return { wrapper, model }
}

const box = (key: string) => document.querySelector<HTMLElement>(`[data-testid="bulk-on-custom-${key}"]`)

async function tick(key: string) {
  box(key)!.click()
  await flushPromises()
}

describe('bulk custom fields', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('lists the entity fields in position order', async () => {
    await mountFields([field(2, 'ref', 'Referência', 2), field(1, 'notes', 'Observações', 1)])

    expect(request).toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'person', page_size: 100 } })
    expect(document.body.textContent).toContain('Campos personalizados')
    const keys = [...document.querySelectorAll('[data-testid^="bulk-on-custom-"]')].map(e => e.getAttribute('data-testid'))
    expect(keys).toEqual(['bulk-on-custom-notes', 'bulk-on-custom-ref'])
  })

  it('renders nothing without fields', async () => {
    const { wrapper } = await mountFields([])
    expect(document.body.textContent).not.toContain('Campos personalizados')
    expect(wrapper.findComponent(CustomFieldInput).exists()).toBe(false)
  })

  it('ticking adds the key empty, typing sets it, unticking removes it', async () => {
    const { wrapper, model } = await mountFields([field(1, 'notes', 'Observações', 1)])

    await tick('notes')
    expect(model.value).toEqual({ notes: null })
    expect(document.body.textContent).toContain('Deixe vazio para limpar.')

    wrapper.findComponent(CustomFieldInput).vm.$emit('update:modelValue', 'Wagner Vinicius')
    await flushPromises()
    expect(model.value).toEqual({ notes: 'Wagner Vinicius' })

    await tick('notes')
    expect(model.value).toEqual({})
    expect(wrapper.findComponent(CustomFieldInput).exists()).toBe(false)
  })

  it('resetting the model unticks everything', async () => {
    const { wrapper, model } = await mountFields([field(1, 'notes', 'Observações', 1)])
    await tick('notes')
    expect(wrapper.findComponent(CustomFieldInput).exists()).toBe(true)

    model.value = {}
    await flushPromises()

    expect(wrapper.findComponent(CustomFieldInput).exists()).toBe(false)
  })

  it('shows nothing when loading fails', async () => {
    request.mockRejectedValue(new Error('boom'))
    const wrapper = await mountSuspended(BulkCustomFields, { props: { entity: 'deal', modelValue: {} } })
    await flushPromises()
    expect(wrapper.text()).toBe('')
  })
})
