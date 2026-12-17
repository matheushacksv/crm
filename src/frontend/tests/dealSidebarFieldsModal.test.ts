import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import DealSidebarFieldsModal from '~/components/DealSidebarFieldsModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const ACME = { id: 'c1', name: 'Acme', role: 'admin' as const }
const FIELDS = [{ key: 'name', label: 'Nome' }, { key: 'cpf', label: 'CPF' }, { key: 'tags', label: 'Etiquetas' }]

async function mountModal() {
  const wrapper = await mountSuspended(DealSidebarFieldsModal, {
    props: { open: true, section: 'person', title: 'Pessoa', fields: FIELDS },
    attachTo: document.body
  })
  await flushPromises()
  return wrapper
}

// The modal is teleported to <body>.
const rows = () => [...document.querySelectorAll('[data-testid="sidebar-field"]')]
const labels = () => rows().map(r => r.querySelector('span')!.textContent)
const click = async (selector: string, row?: number) => {
  const scope = row === undefined ? document : rows()[row]!
  scope.querySelector<HTMLElement>(selector)!.click()
  await flushPromises()
}

describe('deal sidebar fields modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { ...ACME }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('lists the fields in the default order, all shown', async () => {
    await mountModal()

    expect(labels()).toEqual(['Nome', 'CPF', 'Etiquetas'])
    expect(rows().map(r => r.querySelector('[role="checkbox"]')!.getAttribute('aria-checked'))).toEqual(['true', 'true', 'true'])
    expect(rows()[0]!.querySelector<HTMLButtonElement>('[data-testid="sidebar-field-up"]')!.disabled).toBe(true)
    expect(rows()[2]!.querySelector<HTMLButtonElement>('[data-testid="sidebar-field-down"]')!.disabled).toBe(true)
  })

  it('starts from the saved layout', async () => {
    useCompany().company.value = { ...ACME, deal_sidebar: { sections: [], fields: { person: { order: ['tags'], hidden: ['cpf'] } } } }
    await mountModal()

    expect(labels()).toEqual(['Etiquetas', 'Nome', 'CPF'])
    expect(rows()[2]!.querySelector('[role="checkbox"]')!.getAttribute('aria-checked')).toBe('false')
  })

  it('saves the whole layout with the new order and hidden fields', async () => {
    const other = { order: ['y', 'x'], hidden: [] }
    const layout = { sections: ['person'], fields: { deal: other } }
    useCompany().company.value = { ...ACME, deal_sidebar: layout }
    request.mockImplementation((_url: string, opts: { body: Record<string, unknown> }) => ({ ...ACME, ...opts.body }))
    const wrapper = await mountModal()

    await click('[data-testid="sidebar-field-down"]', 0)
    await click('[role="checkbox"]', 0)
    expect(labels()).toEqual(['CPF', 'Nome', 'Etiquetas'])
    await click('[data-testid="sidebar-fields-save"]')

    const saved = { sections: ['person'], fields: { deal: other, person: { order: ['cpf', 'name', 'tags'], hidden: ['cpf'] } } }
    expect(request).toHaveBeenCalledWith('/companies/c1', { method: 'PATCH', body: { deal_sidebar: saved } })
    expect(useCompany().company.value!.deal_sidebar).toEqual(saved)
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('shows a hidden field again', async () => {
    useCompany().company.value = { ...ACME, deal_sidebar: { sections: [], fields: { person: { order: [], hidden: ['cpf'] } } } }
    request.mockImplementation((_url: string, opts: { body: Record<string, unknown> }) => ({ ...ACME, ...opts.body }))
    await mountModal()

    await click('[role="checkbox"]', 1)
    await click('[data-testid="sidebar-fields-save"]')

    expect(request).toHaveBeenCalledWith('/companies/c1', {
      method: 'PATCH',
      body: { deal_sidebar: { sections: [], fields: { person: { order: ['name', 'cpf', 'tags'], hidden: [] } } } }
    })
  })

  it('saves nothing on Cancelar', async () => {
    const wrapper = await mountModal()

    await click('[data-testid="sidebar-field-down"]', 0)
    await click('[data-testid="sidebar-fields-cancel"]')

    expect(request).not.toHaveBeenCalled()
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('toasts and stays open when saving fails', async () => {
    request.mockRejectedValue(new Error('boom'))
    const wrapper = await mountModal()

    await click('[data-testid="sidebar-fields-save"]')

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível salvar o layout', color: 'error' }))
    expect(wrapper.emitted('update:open')).toBeUndefined()
    expect(useCompany().company.value).toEqual(ACME)
  })
})
