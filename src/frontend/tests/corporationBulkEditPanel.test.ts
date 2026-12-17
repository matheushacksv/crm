import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import USelect from '@nuxt/ui/components/Select.vue'
import { UApp } from '#components'
import CorporationBulkEditPanel from '~/components/CorporationBulkEditPanel.vue'
import CustomFieldInput from '~/components/CustomFieldInput.vue'
import MemberSelect from '~/components/MemberSelect.vue'
import TagSelect from '~/components/TagSelect.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const SELECTION = { ids: [4, 5] }

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })

let write = vi.fn()
let customFields: unknown[] = []

function serve() {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method) return write(url, opts)
    if (url.endsWith('/custom-fields')) return page(customFields)
    if (url.endsWith('/members')) return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url.endsWith('/tags')) return page([{ id: 1, name: 'VIP', color: '#FF0000' }])
    throw new Error(`unexpected ${url}`)
  })
}

let mounted: { unmount: () => void } | undefined
let events: { saved: number, open: boolean[] }

async function mountPanel() {
  events = { saved: 0, open: [] }
  const props = reactive({ open: true })
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(CorporationBulkEditPanel, {
    'open': props.open,
    'count': 2,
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

const el = <T extends HTMLElement = HTMLElement>(testid: string) => document.querySelector<T>(`[data-testid="${testid}"]`)

async function tick(field: string) {
  el(`bulk-on-${field}`)!.click()
  await flushPromises()
}

async function type(field: string, value: string) {
  const input = el<HTMLInputElement>(`bulk-${field}`)!
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function apply() {
  el('bulk-apply')!.click()
  await flushPromises()
}

const sent = () => write.mock.calls.find(([url]) => url.endsWith('/corporations/bulk-update'))?.[1].body

describe('corporation bulk edit panel', () => {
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

  it('applies only the ticked fields, trimmed, an empty one clearing it', async () => {
    const { wrapper } = await mountPanel()
    expect(document.body.textContent).toContain('Editar 2 empresas')
    expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(true)

    await tick('owner_id')
    wrapper.findComponent(MemberSelect).vm.$emit('update:modelValue', 3)
    await tick('segment')
    await type('segment', ' Indústria ')
    await tick('city')
    await tick('state')
    wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'bulk-state')!.vm.$emit('update:modelValue', 'SP')
    await apply()

    expect(write).toHaveBeenCalledWith('/companies/c1/corporations/bulk-update', {
      method: 'POST',
      body: { selection: SELECTION, changes: { owner_id: 3, segment: 'Indústria', city: '', state: 'SP' } }
    })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '2 empresas atualizadas', color: 'success' }))
    expect(events).toEqual({ saved: 1, open: [false] })
  })

  it('clears the state and the owner', async () => {
    write = vi.fn(async () => ({ count: 1 }))
    await mountPanel()
    await tick('state')
    await tick('owner_id')

    await apply()

    expect(sent().changes).toEqual({ owner_id: null, state: '' })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: '1 empresa atualizada' }))
  })

  it('needs a tag to add or remove, not to replace', async () => {
    const { wrapper } = await mountPanel()
    await tick('tags')

    await apply()
    expect(el('bulk-error')!.textContent).toContain('Escolha ao menos uma etiqueta.')
    expect(write).not.toHaveBeenCalled()

    wrapper.findComponent(TagSelect).vm.$emit('update:modelValue', [1])
    document.querySelectorAll<HTMLButtonElement>('[data-testid="bulk-tag-mode"] button')[1]!.click()
    await apply()
    expect(sent().changes).toEqual({ tags: { mode: 'remove', ids: [1] } })
  })

  it('shows the API error and stays open', async () => {
    write = vi.fn(async () => {
      throw Object.assign(new Error('422'), { status: 422, data: { detail: 'Invalid state.' } })
    })
    await mountPanel()
    await tick('website')

    await apply()

    expect(el('bulk-error')!.textContent).toContain('Invalid state.')
    expect(events).toEqual({ saved: 0, open: [] })
  })

  it('starts over on every open', async () => {
    const { props } = await mountPanel()
    await tick('tags')
    await tick('street')
    await apply()
    props.open = false
    await flushPromises()

    props.open = true
    await flushPromises()

    expect(el('bulk-error')).toBeNull()
    expect(el('bulk-street')).toBeNull()
    expect(el('bulk-apply')!.hasAttribute('disabled')).toBe(true)
  })

  describe('custom fields', () => {
    const FIELDS = [
      { id: 1, entity: 'corporation', key: 'notes', name: 'Observações', field_type: 'text', position: 1, options: [] },
      { id: 2, entity: 'corporation', key: 'ref', name: 'Referência', field_type: 'text', position: 2, options: [] }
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

      await tick('owner_id')
      await apply()

      expect(sent().changes).not.toHaveProperty('custom_fields')
    })
  })
})
