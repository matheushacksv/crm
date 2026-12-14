import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import CorporationEditModal, { type EditableCorporation } from '~/components/CorporationEditModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const CORPORATION: EditableCorporation = {
  id: 4,
  name: 'Acme Ltda',
  cnpj: '11222333000181',
  website: 'acme.com.br',
  segment: 'Indústria',
  zip_code: '01310100',
  street: 'Av. Paulista',
  number: '1000',
  complement: '',
  neighborhood: 'Bela Vista',
  city: 'São Paulo',
  state: 'SP',
  owner_id: 3,
  tags: [{ id: 1 }],
  phones: [{ number: '+551133334444', type: 'work', is_primary: true }],
  emails: []
}

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

function mockApi(write: () => unknown = () => CORPORATION) {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method) return write()
    if (url === '/companies/c1/members') return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url === '/companies/c1/tags') return page([{ id: 1, name: 'Cliente', color: '#00AA00' }])
    throw new Error(`unexpected ${url}`)
  })
}

async function mountModal(corporation = CORPORATION) {
  const events: Record<string, unknown[][]> = { saved: [], open: [] }
  await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(CorporationEditModal, {
    'open': true,
    corporation,
    'onSaved': (...args: unknown[]) => events.saved!.push(args),
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args)
  }))), { attachTo: document.body })
  await flushPromises()
  return events
}

function field(label: string) {
  const labelEl = [...document.querySelectorAll('label')].find(l => l.textContent?.trim() === label)!
  return document.getElementById(labelEl.getAttribute('for')!) as HTMLInputElement
}

async function setValue(el: HTMLInputElement, value: string) {
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function submit() {
  document.querySelector('#corporation-edit-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

function writes() {
  return request.mock.calls.filter(([, opts]) => opts?.method)
}

describe('corporation edit modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('saves the corporation as it is', async () => {
    mockApi()
    const events = await mountModal()

    expect(field('CNPJ').value).toBe('11.222.333/0001-81')
    expect(field('CEP').value).toBe('01310-100')
    await submit()

    expect(writes()).toEqual([['/companies/c1/corporations/4', {
      method: 'PATCH',
      body: {
        name: 'Acme Ltda',
        cnpj: '11.222.333/0001-81',
        zip_code: '01310-100',
        state: 'SP',
        website: 'acme.com.br',
        segment: 'Indústria',
        street: 'Av. Paulista',
        number: '1000',
        complement: '',
        neighborhood: 'Bela Vista',
        city: 'São Paulo',
        owner_id: 3,
        tag_ids: [1],
        phones: [{ number: '(11) 3333-4444', type: 'work', is_primary: true }],
        emails: []
      }
    }]])
    expect(events.saved).toHaveLength(1)
    expect(events.open).toEqual([[false]])
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Empresa atualizada' }))
  })

  it('sends trimmed text, no state and no owner', async () => {
    mockApi()
    await mountModal({ ...CORPORATION, state: '', owner_id: null })

    await setValue(field('Complemento'), ' sala 5 ')
    await submit()

    expect(writes()[0]![1].body).toMatchObject({ complement: 'sala 5', state: '', owner_id: null })
  })

  it('checks the name, CEP, phones and e-mails', async () => {
    mockApi()
    await mountModal()

    await setValue(field('Nome'), ' ')
    await setValue(field('CEP'), '0131')
    document.querySelector<HTMLButtonElement>('[data-testid="add-emails"]')!.click()
    await flushPromises()
    await setValue(document.querySelector<HTMLInputElement>('input[aria-label="E-mail"]')!, 'acme@')
    await submit()

    for (const message of ['Informe o nome.', 'CEP inválido', 'E-mail inválido']) {
      expect(document.body.textContent).toContain(message)
    }
    expect(writes()).toEqual([])
  })

  it('shows the API error and stays open', async () => {
    mockApi(() => {
      throw new Error('boom')
    })
    const events = await mountModal()

    await submit()

    expect(document.querySelector('[data-testid="corporation-edit-error"]')).not.toBeNull()
    expect(events.open).toEqual([])
  })
})
