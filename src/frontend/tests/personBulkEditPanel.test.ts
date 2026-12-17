import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import ContactPicker from '~/components/ContactPicker.vue'
import CustomFieldInput from '~/components/CustomFieldInput.vue'
import MemberSelect from '~/components/MemberSelect.vue'
import PersonBulkEditPanel from '~/components/PersonBulkEditPanel.vue'
import TagSelect from '~/components/TagSelect.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const SELECTION = { all: true, search: 'wagner', exclude_ids: [3] }

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

let write = vi.fn()
let customFields: unknown[] = []

function serve() {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method) return write(url, opts)
    if (url.endsWith('/custom-fields')) return page(customFields)
    if (url.endsWith('/members')) return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url.endsWith('/tags')) return page([{ id: 1, name: 'VIP', color: '#FF0000' }])
    if (url.endsWith('/corporations')) return page([])
    throw new Error(`unexpected ${url}`)
  })
}

let mounted: { unmount: () => void } | undefined
let events: { saved: number, open: boolean[] }

async function mountPanel() {
  events = { saved: 0, open: [] }
  const props = reactive({ open: true })
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(PersonBulkEditPanel, {
    'open': props.open,
    'count': 5,
    'selection': SELECTION,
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

const el = (testid: string) => document.querySelector<HTMLElement>(`[data-testid="${testid}"]`)

async function tick(field: string) {
  el(`bulk-on-${field}`)!.click()
  await flushPromises()
}

async function apply() {
  el('bulk-apply')!.click()
  await flushPromises()
}

const sent = () => write.mock.calls.find(([url]) => url.endsWith('/people/bulk-update'))?.[1].body

describe('person bulk edit panel', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    customFields = []
    write = vi.fn(async () => ({ count: 5 }))
    serve()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('applies only the ticked fields to the selection', async () => {
    const { wrapper } = await mountPanel()
    expect(document.body.textContent).toContain('Editar 5 pessoas')
    expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(true)

    await tick('owner')
    wrapper.findComponent(MemberSelect).vm.$emit('update:modelValue', 3)
    await tick('tags')
    wrapper.findComponent(TagSelect).vm.$emit('update:modelValue', [1])
    await apply()

    expect(write).toHaveBeenCalledWith('/companies/c1/people/bulk-update', {
      method: 'POST',
      body: { selection: SELECTION, changes: { owner_id: 3, tags: { mode: 'add', ids: [1] } } }
    })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '5 pessoas atualizadas', color: 'success' }))
    expect(events).toEqual({ saved: 1, open: [false] })
  })

  it('needs a tag to add or remove, not to replace', async () => {
    await mountPanel()
    await tick('tags')

    await apply()
    expect(el('bulk-error')!.textContent).toContain('Escolha ao menos uma etiqueta.')
    expect(write).not.toHaveBeenCalled()

    document.querySelectorAll<HTMLButtonElement>('[data-testid="bulk-tag-mode"] button')[2]!.click()
    await flushPromises()
    await apply()
    expect(sent().changes).toEqual({ tags: { mode: 'replace', ids: [] } })
  })

  it('removes the corporation, or sets a new one created first', async () => {
    write = vi.fn(async (url: string) => url.endsWith('/corporations') ? { id: 40 } : { count: 1 })
    const { wrapper } = await mountPanel()
    await tick('corporation')

    await apply()
    expect(sent().changes).toEqual({ corporation_id: null })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '1 pessoa atualizada' }))

    write.mockClear()
    wrapper.findComponent(PersonBulkEditPanel).vm.$emit('update:open', true) // reopen
    await flushPromises()
    await tick('corporation')
    wrapper.findComponent(ContactPicker).vm.$emit('update:modelValue', { id: null, name: 'Acme SA', phones: [], emails: [] })
    await apply()

    expect(write).toHaveBeenCalledWith('/companies/c1/corporations', { method: 'POST', body: { name: 'Acme SA' } })
    expect(sent().changes).toEqual({ corporation_id: 40 })
  })

  it('shows the API error and stays open', async () => {
    write = vi.fn(async () => {
      throw Object.assign(new Error('422'), { status: 422, data: { detail: 'Too many people at once (max 1000).' } })
    })
    await mountPanel()
    await tick('owner')

    await apply()

    expect(el('bulk-error')!.textContent).toContain('Too many people at once')
    expect(events).toEqual({ saved: 0, open: [] })
  })

  it('starts over on every open', async () => {
    const { props } = await mountPanel()
    await tick('tags')
    await apply()
    props.open = false
    await flushPromises()

    props.open = true
    await flushPromises()

    expect(el('bulk-error')).toBeNull()
    expect(el('bulk-tag-mode')).toBeNull()
    expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(true)
  })

  describe('custom fields', () => {
    const FIELDS = [
      { id: 1, entity: 'person', key: 'notes', name: 'Observações', field_type: 'text', position: 1, options: [] },
      { id: 2, entity: 'person', key: 'ref', name: 'Referência', field_type: 'text', position: 2, options: [] }
    ]

    it('sends the ticked ones alone, an empty one as null', async () => {
      customFields = FIELDS
      const { wrapper } = await mountPanel()
      expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(true)

      await tick('custom-notes')
      expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(false)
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
      expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(true)

      await tick('owner')
      await apply()

      expect(sent().changes).not.toHaveProperty('custom_fields')
    })
  })
})
