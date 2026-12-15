import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import TagCreateModal from '~/components/TagCreateModal.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

async function mountModal(name = '') {
  const wrapper = await mountSuspended(TagCreateModal, {
    props: { open: true, entity: 'deal', name },
    attachTo: document.body
  })
  await flushPromises()
  return wrapper
}

// The modal is teleported to <body>, so its fields are queried on the document.
function nameInput() {
  return document.querySelector<HTMLInputElement>('input[placeholder="Ex.: Indicação"]')!
}

async function submit() {
  document.querySelector('#tag-create-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

describe('tag create modal', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('limits the name to 30 characters, also when typed in the tag picker', async () => {
    await mountModal('x'.repeat(40))
    expect(nameInput().maxLength).toBe(30)
    expect(nameInput().value).toBe('x'.repeat(30))
  })

  it('creates the tag with the typed name and the picked color', async () => {
    const tag = { id: 6, name: 'Frio', color: '#3b82f6' }
    request.mockResolvedValue(tag)
    const wrapper = await mountModal(' Frio ')

    expect(nameInput().value).toBe('Frio')
    document.querySelector<HTMLButtonElement>('[aria-label="Azul"]')!.click()
    await flushPromises()
    expect(document.querySelector('[aria-label="Azul"]')!.getAttribute('aria-checked')).toBe('true')
    await submit()

    expect(request).toHaveBeenCalledWith('/companies/c1/tags', {
      method: 'POST',
      body: { name: 'Frio', color: '#3b82f6', entity: 'deal' }
    })
    expect(wrapper.emitted('created')).toEqual([[tag]])
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('requires a name', async () => {
    await mountModal()

    await submit()

    expect(document.body.textContent).toContain('Informe o nome.')
    expect(request).not.toHaveBeenCalled()
  })

  it('shows the API error and stays open', async () => {
    request.mockRejectedValue(Object.assign(new Error('409'), {
      name: 'FetchError', status: 409, data: { detail: 'A tag with this name already exists.' }
    }))
    const wrapper = await mountModal('Quente')

    await submit()

    expect(document.querySelector('[data-testid="tag-create-error"]')!.textContent).toContain('already exists')
    expect(wrapper.emitted('created')).toBeUndefined()
  })
})
