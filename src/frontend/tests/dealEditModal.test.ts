import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import ContactPicker from '~/components/ContactPicker.vue'
import DealEditModal, { type EditableDeal } from '~/components/DealEditModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const DEAL: EditableDeal = {
  id: 5,
  name: 'Implantação',
  value: '15000.5',
  person_id: 7,
  person_name: 'Ana Lima',
  corporation_id: 4,
  corporation_name: 'Acme SA',
  owner_id: 3,
  tags: [{ id: 1 }]
}

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

function mockApi(write: (url: string, opts: { method: string, body?: unknown }) => unknown = () => ({ id: 9 })) {
  request.mockImplementation(async (url: string, opts?: { method?: string, body?: unknown }) => {
    if (opts?.method) return write(url, opts as { method: string, body?: unknown })
    if (url === '/companies/c1/members') return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url === '/companies/c1/tags') return page([{ id: 1, name: 'VIP', color: '#FF0000' }])
    if (url === '/companies/c1/corporations' || url === '/companies/c1/people') return page([])
    throw new Error(`unexpected ${url}`)
  })
}

async function mountModal(deal = DEAL, focus?: 'value') {
  const events: Record<string, unknown[][]> = { saved: [], open: [] }
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealEditModal, {
    'open': true,
    deal,
    focus,
    'onSaved': (...args: unknown[]) => events.saved!.push(args),
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args)
  }))), { attachTo: document.body })
  await flushPromises()
  return { wrapper, events }
}

async function setValue(el: HTMLInputElement, value: string) {
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function click(selector: string, index = 0) {
  document.querySelectorAll<HTMLButtonElement>(selector)[index]!.click()
  await flushPromises()
}

async function submit() {
  document.querySelector('#deal-edit-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

function writes() {
  return request.mock.calls.filter(([, opts]) => opts?.method)
}

function field(label: string) {
  const labelEl = [...document.querySelectorAll('label')].find(l => l.textContent?.trim().replace('*', '') === label)!
  return document.getElementById(labelEl.getAttribute('for')!) as HTMLInputElement
}

describe('deal edit modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('saves the deal as it is', async () => {
    mockApi()
    const { events } = await mountModal()

    expect(field('Valor (R$)').value).toBe('15.000,50')
    await submit()

    expect(writes()).toEqual([['/companies/c1/deals/5', {
      method: 'PATCH',
      body: { name: 'Implantação', value: '15000.50', person_id: 7, corporation_id: 4, owner_id: 3, tag_ids: [1] }
    }]])
    expect(events.saved).toHaveLength(1)
    expect(events.open).toEqual([[false]])
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Negócio atualizado' }))
  })

  it('edits the title and value, and removes the corporation', async () => {
    mockApi()
    await mountModal()

    await setValue(field('Título'), ' Renovação ')
    await setValue(field('Valor (R$)'), '2.500,75')
    await click('button[aria-label="Remover empresa"]')
    await submit()

    expect(writes()[0]![1].body).toMatchObject({ name: 'Renovação', value: '2500.75', person_id: 7, corporation_id: null })
  })

  it('creates a new person before saving the deal', async () => {
    mockApi(url => (url.endsWith('/people') ? { id: 12, name: 'Nova', phones: [], emails: [] } : DEAL))
    const { wrapper } = await mountModal()

    wrapper.findAllComponents(ContactPicker)[0]!.vm.$emit('update:modelValue', { id: null, name: 'Nova', phones: [], emails: [] })
    await flushPromises()
    await submit()

    expect(writes()).toEqual([
      ['/companies/c1/people', { method: 'POST', body: { name: 'Nova' } }],
      ['/companies/c1/deals/5', expect.objectContaining({ body: expect.objectContaining({ person_id: 12 }) })]
    ])
  })

  it('checks the title, the value and that a contact is left', async () => {
    mockApi()
    await mountModal()

    await setValue(field('Título'), ' ')
    await setValue(field('Valor (R$)'), 'abc')
    await click('button[aria-label="Remover pessoa"]')
    await click('button[aria-label="Remover empresa"]')
    await submit()

    for (const message of ['Informe o título.', 'Informe um valor válido', 'Informe uma pessoa ou uma empresa.']) {
      expect(document.body.textContent).toContain(message)
    }
    expect(writes()).toEqual([])
  })

  it('opens on the value field when asked', async () => {
    mockApi()
    await mountModal(DEAL, 'value')

    expect(document.activeElement).toBe(field('Valor (R$)'))
  })

  it('shows the API error and stays open', async () => {
    mockApi(() => {
      throw new Error('boom')
    })
    const { events } = await mountModal()

    await submit()

    expect(document.querySelector('[data-testid="deal-edit-error"]')).not.toBeNull()
    expect(events.open).toEqual([])
  })
})
