import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import DealCardSettingsModal from '~/components/DealCardSettingsModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const ACME = { id: 'c1', name: 'Acme', role: 'admin' as const }

async function mountModal() {
  const wrapper = await mountSuspended(DealCardSettingsModal, { props: { open: true }, attachTo: document.body })
  await flushPromises()
  return wrapper
}

// The modal is teleported to <body>.
function checkbox(group: 'deal-card-fields' | 'deal-tooltip-fields', label: string) {
  const labels = [...document.querySelectorAll(`[data-testid="${group}"] label`)]
  const id = labels.find(l => l.textContent?.trim() === label)!.getAttribute('for')!
  return document.getElementById(id)!
}

async function save() {
  document.querySelector<HTMLButtonElement>('[data-testid="deal-card-save"]')!.click()
  await flushPromises()
}

describe('deal card settings modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { ...ACME }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('starts from the defaults and saves the checked fields in list order', async () => {
    const saved = { ...ACME, deal_card: { card: ['tags', 'contact', 'owner', 'value'], tooltip: ['value'] } }
    request.mockResolvedValue(saved)
    const wrapper = await mountModal()

    expect(checkbox('deal-card-fields', 'Etiquetas').getAttribute('aria-checked')).toBe('true')
    expect(checkbox('deal-card-fields', 'Valor').getAttribute('aria-checked')).toBe('false')
    checkbox('deal-card-fields', 'Valor').click()
    for (const label of ['Etiquetas', 'Empresa / pessoa', 'Proprietário', 'Tempo na etapa']) {
      checkbox('deal-tooltip-fields', label).click()
      await flushPromises() // one click at a time, like a user
    }
    await save()

    expect(request).toHaveBeenCalledWith('/companies/c1', {
      method: 'PATCH',
      body: { deal_card: { card: ['tags', 'contact', 'owner', 'value'], tooltip: ['value'] } }
    })
    expect(useCompany().company.value).toEqual(saved)
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Cards atualizados' }))
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('starts from the saved company layout', async () => {
    useCompany().company.value = { ...ACME, deal_card: { card: ['value'], tooltip: ['created_at'] } }
    await mountModal()

    expect(checkbox('deal-card-fields', 'Valor').getAttribute('aria-checked')).toBe('true')
    expect(checkbox('deal-card-fields', 'Etiquetas').getAttribute('aria-checked')).toBe('false')
    expect(checkbox('deal-tooltip-fields', 'Data de criação').getAttribute('aria-checked')).toBe('true')
  })

  it('shows the API error and stays open', async () => {
    request.mockRejectedValue(Object.assign(new Error('403'), {
      name: 'FetchError', status: 403, data: { detail: 'Only owners and admins can update the company.' }
    }))
    const wrapper = await mountModal()

    await save()

    expect(document.querySelector('[data-testid="deal-card-error"]')!.textContent).toContain('Only owners and admins')
    expect(wrapper.emitted('update:open')).toBeUndefined()
  })
})
