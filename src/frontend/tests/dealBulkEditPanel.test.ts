import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import USelect from '@nuxt/ui/components/Select.vue'
import USelectMenu from '@nuxt/ui/components/SelectMenu.vue'
import { UApp } from '#components'
import CustomFieldInput from '~/components/CustomFieldInput.vue'
import ContactPicker from '~/components/ContactPicker.vue'
import DealBulkEditPanel from '~/components/DealBulkEditPanel.vue'
import MemberSelect from '~/components/MemberSelect.vue'
import TagSelect from '~/components/TagSelect.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const PIPELINES = [
  { id: 1, name: 'Vendas', stages: [{ id: 11, name: 'Qualificado' }, { id: 12, name: 'Proposta' }] },
  { id: 2, name: 'Pós-venda', stages: [{ id: 21, name: 'Onboarding' }] }
]
const SELECTION = { ids: [7, 8] }

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

let write = vi.fn()
let customFields: unknown[] = []

function serve() {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method) return write(url, opts)
    if (url.endsWith('/custom-fields')) return page(customFields)
    if (url.endsWith('/members')) return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url.endsWith('/tags')) return page([{ id: 1, name: 'VIP', color: '#FF0000' }])
    if (url.endsWith('/people') || url.endsWith('/corporations')) return page([])
    if (url.endsWith('/lost-reasons')) return [{ id: 1, name: 'Preço' }]
    throw new Error(`unexpected ${url}`)
  })
}

let mounted: { unmount: () => void } | undefined
let events: { saved: number, open: boolean[] }

async function mountPanel(open = true) {
  events = { saved: 0, open: [] }
  const props = reactive({ open })
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealBulkEditPanel, {
    'open': props.open,
    'count': 2,
    'selection': SELECTION,
    'pipelines': PIPELINES,
    'onSaved': () => events.saved++,
    'onUpdate:open': (value: boolean) => {
      events.open.push(value)
      props.open = value
    }
  }))), { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return { wrapper, props }
}

const el = <T extends HTMLElement = HTMLElement>(testid: string) => document.querySelector<T>(`[data-testid="${testid}"]`)!

async function tick(field: string) {
  el(`bulk-on-${field}`).click()
  await flushPromises()
}

async function apply() {
  el('bulk-apply').click()
  await flushPromises()
}

function select(wrapper: Awaited<ReturnType<typeof mountPanel>>['wrapper'], testid: string, value: unknown) {
  wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === testid)!.vm.$emit('update:modelValue', value)
  return flushPromises()
}

const sent = () => write.mock.calls.find(([url]) => url.endsWith('/bulk-update'))?.[1].body

describe('deal bulk edit panel', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    customFields = []
    write = vi.fn(async () => ({ count: 2 }))
    serve()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('applies only the ticked fields to the selection', async () => {
    const { wrapper } = await mountPanel()
    expect(document.body.textContent).toContain('Editar 2 negócios')
    expect(el('bulk-apply').hasAttribute('disabled')).toBe(true)

    await tick('value')
    const value = el<HTMLInputElement>('bulk-value')
    value.value = '2.500,75'
    value.dispatchEvent(new Event('input'))
    await tick('stage')
    await select(wrapper, 'bulk-pipeline', 2)
    await tick('owner')
    wrapper.findComponent(MemberSelect).vm.$emit('update:modelValue', 3)
    await tick('status')
    await select(wrapper, 'bulk-status', 'won')
    await apply()

    expect(write).toHaveBeenCalledWith('/companies/c1/deals/bulk-update', {
      method: 'POST',
      body: { selection: SELECTION, changes: { value: '2500.75', pipeline_id: 2, stage_id: 21, owner_id: 3, status: 'won' } }
    })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '2 negócios atualizados', color: 'success' }))
    expect(events).toEqual({ saved: 1, open: [false] })
  })

  it('adds, removes or replaces tags, and needs one unless replacing', async () => {
    const { wrapper } = await mountPanel()
    await tick('tags')

    await apply()
    expect(el('bulk-error').textContent).toContain('Escolha ao menos uma etiqueta.')
    expect(write).not.toHaveBeenCalled()

    wrapper.findComponent(TagSelect).vm.$emit('update:modelValue', [1])
    document.querySelectorAll<HTMLButtonElement>('[data-testid="bulk-tag-mode"] button')[1]!.click() // Remover
    await apply()
    expect(sent().changes).toEqual({ tags: { mode: 'remove', ids: [1] } })
  })

  it('replaces the tags with none', async () => {
    await mountPanel()
    await tick('tags')
    document.querySelectorAll<HTMLButtonElement>('[data-testid="bulk-tag-mode"] button')[2]!.click()
    await flushPromises()

    await apply()

    expect(sent().changes).toEqual({ tags: { mode: 'replace', ids: [] } })
  })

  it('removes the person and creates a new corporation first', async () => {
    write = vi.fn(async (url: string) => url.endsWith('/corporations') ? { id: 40 } : { count: 2 })
    const { wrapper } = await mountPanel()
    await tick('person')
    await tick('corporation')

    wrapper.findAllComponents(ContactPicker)[1]!.vm.$emit('update:modelValue', { id: null, name: 'Acme SA', phones: [], emails: [] })
    await apply()

    expect(write).toHaveBeenCalledWith('/companies/c1/corporations', { method: 'POST', body: { name: 'Acme SA' } })
    expect(sent().changes).toEqual({ person_id: null, corporation_id: 40 })
  })

  it('marks them lost with a reason and a note', async () => {
    const { wrapper } = await mountPanel()
    await tick('status')
    await select(wrapper, 'bulk-status', 'lost')

    const reason = wrapper.findAllComponents(USelectMenu).find(s => s.vm.$attrs['data-testid'] === 'bulk-lost-reason')!
    expect(reason.props('items')).toEqual(['Preço'])
    reason.vm.$emit('update:modelValue', 'Preço')
    const note = el<HTMLTextAreaElement>('bulk-lost-note')
    note.value = ' Caro demais '
    note.dispatchEvent(new Event('input'))
    await apply()

    expect(sent().changes).toEqual({ status: 'lost', lost_reason: 'Preço', lost_note: 'Caro demais' })
  })

  it('asks what the reason is when it is Outro, and works without the list', async () => {
    request.mockImplementation(async (url: string, opts?: { method?: string }) => {
      if (url.endsWith('/lost-reasons')) throw new Error('boom')
      if (opts?.method) return write(url, opts)
      return page([])
    })
    const { wrapper } = await mountPanel()
    await tick('status')
    await select(wrapper, 'bulk-status', 'lost')

    const reason = wrapper.findAllComponents(USelectMenu).find(s => s.vm.$attrs['data-testid'] === 'bulk-lost-reason')!
    expect(reason.props('items')).toEqual([])
    reason.vm.$emit('update:modelValue', 'Outro')
    await flushPromises()
    expect(el<HTMLButtonElement>('bulk-apply').disabled).toBe(true)
    const detail = document.querySelector<HTMLInputElement>('input[data-testid="bulk-lost-detail"], [data-testid="bulk-lost-detail"] input')!
    detail.value = ' Sumiu '
    detail.dispatchEvent(new Event('input'))
    await flushPromises()
    await apply()

    expect(sent().changes).toEqual({ status: 'lost', lost_reason: 'Outro', lost_note: '', lost_reason_detail: 'Sumiu' })
  })

  it('refuses an invalid value', async () => {
    await mountPanel()
    await tick('value')
    const value = el<HTMLInputElement>('bulk-value')
    value.value = 'abc'
    value.dispatchEvent(new Event('input'))

    await apply()

    expect(el('bulk-error').textContent).toContain('Informe um valor válido')
    expect(write).not.toHaveBeenCalled()
  })

  it('shows the API error and stays open', async () => {
    write = vi.fn(async () => {
      throw Object.assign(new Error('422'), { status: 422, data: { detail: 'Too many deals at once (max 1000).' } })
    })
    await mountPanel()
    await tick('owner')

    await apply()

    expect(el('bulk-error').textContent).toContain('Too many deals at once')
    expect(events).toEqual({ saved: 0, open: [] })
  })

  it('starts over on every open', async () => {
    const { props } = await mountPanel()
    await tick('value')
    await tick('tags')
    await apply() // no tag picked: an error
    expect(el('bulk-error')).not.toBeNull()
    props.open = false
    await flushPromises()

    props.open = true
    await flushPromises()

    expect(el('bulk-value')).toBeNull()
    expect(el('bulk-apply').hasAttribute('disabled')).toBe(true)
    expect(el('bulk-error')).toBeNull()
  })

  describe('custom fields', () => {
    const FIELDS = [
      { id: 1, entity: 'deal', key: 'notes', name: 'Observações', field_type: 'text', position: 1, options: [] },
      { id: 2, entity: 'deal', key: 'ref', name: 'Referência', field_type: 'text', position: 2, options: [] }
    ]

    it('sends the ticked ones alone, an empty one as null', async () => {
      customFields = FIELDS
      const { wrapper } = await mountPanel()
      expect(el('bulk-apply').hasAttribute('disabled')).toBe(true)

      await tick('custom-notes')
      expect(el('bulk-apply').hasAttribute('disabled')).toBe(false)
      wrapper.findComponent(CustomFieldInput).vm.$emit('update:modelValue', 'Wagner Vinicius')
      await flushPromises()
      await tick('custom-ref')
      await apply()

      expect(sent().changes).toEqual({ custom_fields: { notes: 'Wagner Vinicius', ref: null } })
    })

    it('leaves custom_fields out when none is ticked, and reopening unticks them', async () => {
      customFields = FIELDS
      const { props } = await mountPanel()
      await tick('custom-notes')
      props.open = false
      await flushPromises()
      props.open = true
      await flushPromises()
      expect(el('bulk-apply').hasAttribute('disabled')).toBe(true)

      await tick('value')
      const value = el<HTMLInputElement>('bulk-value')
      value.value = '10'
      value.dispatchEvent(new Event('input'))
      await flushPromises()
      await apply()

      expect(sent().changes).not.toHaveProperty('custom_fields')
    })
  })
})
