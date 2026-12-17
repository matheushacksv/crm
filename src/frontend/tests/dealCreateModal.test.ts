import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ContactPicker, { type ContactPick } from '~/components/ContactPicker.vue'
import USelect from '@nuxt/ui/components/Select.vue'
import USelectMenu from '@nuxt/ui/components/SelectMenu.vue'
import DealCreateModal from '~/components/DealCreateModal.vue'
import TagCreateModal from '~/components/TagCreateModal.vue'
import type { CustomField, StandardRule } from '~/utils/customFields'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

const PIPELINES = [
  { id: 7, name: 'Vendas', stages: [{ id: 1, name: 'Qualificação' }, { id: 2, name: 'Proposta' }] },
  { id: 8, name: 'Pós-venda', stages: [{ id: 9, name: 'Onboarding' }] }
]

const ANA: ContactPick = {
  id: 8,
  name: 'Ana Lima',
  phones: [{ number: '+5511911112222', type: 'mobile', is_primary: true }],
  emails: []
}
const ACME: ContactPick = { id: 11, name: 'Acme SA', phones: [], emails: [] }

function defaultWrite(url: string, opts?: { method?: string }) {
  let id = 100 // a new corporation
  if (opts?.method === 'PATCH') id = Number(url.split('/').pop())
  else if (url.endsWith('/tags')) id = 6
  else if (url.endsWith('/people')) id = 42
  return { id, name: 'Frio', phones: [], emails: [] }
}

/** GET lookups answer with fixtures; POST/PATCH go to `writes`, which can be overridden. */
function mockApi(writes = vi.fn(defaultWrite), rules: { fields?: CustomField[], standard?: StandardRule[] } = {}) {
  request.mockImplementation((url: string, opts?: { method?: string }) => {
    if (opts?.method) return writes(url, opts)
    if (url.endsWith('/pipelines')) return page(PIPELINES)
    if (url.endsWith('/members')) return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url.endsWith('/tags')) return page([{ id: 5, name: 'Quente' }])
    if (url.endsWith('/custom-fields/standard')) return rules.standard ?? []
    if (url.endsWith('/custom-fields')) return page(rules.fields ?? [])
    return page([]) // contact searches
  })
  return writes
}

type Wrapper = Awaited<ReturnType<typeof mountSuspended>>

async function mountModal(): Promise<Wrapper> {
  const wrapper = await mountSuspended(DealCreateModal, {
    props: { open: true, pipelineId: 7, stageId: 2 },
    attachTo: document.body
  })
  await flushPromises()
  return wrapper
}

// The modal is teleported to <body>, so its fields are queried on the document.
function inputs(placeholder: string) {
  return [...document.querySelectorAll<HTMLInputElement>(`input[placeholder="${placeholder}"]`)]
}

async function type(placeholder: string, value: string, index = 0) {
  const el = inputs(placeholder)[index]!
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function click(testId: string, index = 0) {
  document.querySelectorAll<HTMLElement>(`[data-testid="${testId}"]`)[index]!.click()
  await flushPromises()
}

function picker(wrapper: Wrapper, index: 0 | 1) {
  return wrapper.findAllComponents(ContactPicker)[index]!
}

async function pick(wrapper: Wrapper, index: 0 | 1, value: ContactPick) {
  picker(wrapper, index).vm.$emit('update:modelValue', structuredClone(value))
  await flushPromises()
}

async function submit() {
  document.querySelector('#deal-create-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

const TITLE = 'Ex.: Implantação CRM'

describe('deal create modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    useState('auth-user').value = { id: 3, email: 'bia@acme.com', name: 'Bia', joined_at: '' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('requires a title and a person or corporation, and a valid value', async () => {
    const writes = mockApi()
    await mountModal()

    await type('0,00', 'abc')
    await submit()

    const text = document.body.textContent
    expect(text).toContain('Informe o título.')
    expect(text).toContain('Informe uma pessoa ou uma empresa.')
    expect(text).toContain('Informe um valor válido')
    expect(writes).not.toHaveBeenCalled()
  })

  it('copies the title into a new person until a person is picked', async () => {
    mockApi()
    const wrapper = await mountModal()

    await type(TITLE, ' Carlos Mendes ')
    expect(picker(wrapper, 0).props('modelValue')).toEqual({ id: null, name: 'Carlos Mendes', phones: [], emails: [] })
    expect(document.querySelector('[data-testid="contact-new"]')?.textContent?.trim()).toBe('Novo')

    await pick(wrapper, 0, ANA)
    expect(document.querySelector('[data-testid="contact-new"]')).toBeNull()
    await type(TITLE, 'Renovação')
    expect(picker(wrapper, 0).props('modelValue')).toMatchObject({ id: 8, name: 'Ana Lima' })
  })

  it('creates the new person with the typed phone and e-mail, then the deal in the clicked stage', async () => {
    const writes = mockApi()
    const wrapper = await mountModal()

    await type(TITLE, 'Carlos Mendes')
    await type('0,00', '2.500,75')
    await click('add-phone')
    expect(document.querySelector<HTMLButtonElement>('[data-testid="add-phone"]')!.disabled).toBe(true) // until filled
    await click('add-email')
    await type('Telefone', '(11) 98765-4321')
    await type('E-mail', ' carlos@acme.com ')
    expect(document.querySelector<HTMLButtonElement>('[data-testid="add-phone"]')!.disabled).toBe(false)
    await pick(wrapper, 1, ACME)
    await submit()

    expect(writes).toHaveBeenCalledTimes(2) // the picked corporation is used as is
    expect(writes).toHaveBeenNthCalledWith(1, '/companies/c1/people', {
      method: 'POST',
      body: { name: 'Carlos Mendes', phones: [{ number: '(11) 98765-4321' }], emails: [{ email: 'carlos@acme.com' }] }
    })
    expect(writes).toHaveBeenNthCalledWith(2, '/companies/c1/deals', {
      method: 'POST',
      body: {
        name: 'Carlos Mendes',
        value: '2500.75',
        pipeline_id: 7,
        stage_id: 2,
        owner_id: 3,
        tag_ids: [],
        person_id: 42,
        corporation_id: 11,
        custom_fields: {}
      }
    })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Negócio criado' }))
    expect(wrapper.emitted('created')).toHaveLength(1)
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('shows the phones of a picked person and appends a new one to them', async () => {
    const writes = mockApi()
    const wrapper = await mountModal()

    await pick(wrapper, 0, ANA)
    expect(document.querySelector('[data-testid="contact-existing"]')!.textContent).toContain('(11) 91111-2222')

    await type(TITLE, 'Renovação')
    await click('add-phone')
    await type('Telefone', '(11) 3333-4444')
    await submit()

    expect(writes).toHaveBeenNthCalledWith(1, '/companies/c1/people/8', {
      method: 'PATCH',
      body: { phones: [...ANA.phones, { number: '(11) 3333-4444' }], emails: [] }
    })
    expect(writes).toHaveBeenNthCalledWith(2, '/companies/c1/deals', expect.objectContaining({
      body: expect.objectContaining({ person_id: 8 })
    }))
  })

  it('blocks letters in the phone and validates phone and e-mail before saving', async () => {
    const writes = mockApi()
    const wrapper = await mountModal()

    await type(TITLE, 'Carlos Mendes')
    await click('add-phone')
    await click('add-email')
    const letter = new InputEvent('beforeinput', { data: 'a', cancelable: true })
    const digit = new InputEvent('beforeinput', { data: '9', cancelable: true })
    inputs('Telefone')[0]!.dispatchEvent(letter)
    inputs('Telefone')[0]!.dispatchEvent(digit)
    expect([letter.defaultPrevented, digit.defaultPrevented]).toEqual([true, false])

    await type('Telefone', '(11) 98765-43')
    await type('E-mail', 'noasei')
    await submit()

    const text = document.body.textContent
    expect(text).toContain('Telefone inválido')
    expect(text).toContain('E-mail inválido')
    expect(writes).not.toHaveBeenCalled()

    await pick(wrapper, 0, ACME) // a picked contact with blank extra inputs is fine
    await type('Telefone', '')
    await type('E-mail', '')
    await submit()
    expect(writes).toHaveBeenCalled()
  })

  it('does not save on Enter in a field', async () => {
    mockApi()
    await mountModal()

    const enter = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true, bubbles: true })
    inputs(TITLE)[0]!.dispatchEvent(enter)

    expect(enter.defaultPrevented).toBe(true)
  })

  it('opens the tag modal from the menu and selects the created tag; an existing name is just selected', async () => {
    const writes = mockApi()
    const wrapper = await mountModal()
    const tagModal = () => wrapper.findComponent(TagCreateModal)

    await click('show-tags')
    const menu = wrapper.findComponent(USelectMenu)
    menu.vm.$emit('create', 'quente')
    await flushPromises()
    expect(tagModal().props('open')).toBe(false)

    menu.vm.$emit('create', 'Frio')
    await flushPromises()
    expect(tagModal().props()).toMatchObject({ open: true, name: 'Frio', entity: 'deal' })

    tagModal().vm.$emit('created', { id: 6, name: 'Frio', color: '#3b82f6' })
    await type(TITLE, 'Projeto')
    await pick(wrapper, 0, ANA)
    await submit()

    expect(writes).toHaveBeenLastCalledWith('/companies/c1/deals', expect.objectContaining({
      body: expect.objectContaining({ tag_ids: [5, 6] })
    }))
  })

  it('opens an empty tag modal from "Nova etiqueta"', async () => {
    mockApi()
    const wrapper = await mountModal()

    await click('show-tags')
    await click('new-tag')

    expect(wrapper.findComponent(TagCreateModal).props()).toMatchObject({ open: true, name: '' })
  })

  it('asks for the fields the picked stage requires and sends them', async () => {
    const rule = { is_important: false, is_required: true, all_stages: false, stage_ids: [2] }
    const field = (id: number, key: string, name: string, stageIds: number[]): CustomField => ({
      id, entity: 'deal', key, name, field_type: 'text', position: id, options: [], group_id: null,
      is_important: false, is_required: true, all_stages: false, stage_ids: stageIds
    })
    const writes = mockApi(undefined, {
      fields: [field(1, 'origem', 'Origem', [2]), field(2, 'contrato', 'Contrato', [9])],
      standard: [{ key: 'value', ...rule }, { key: 'tags', ...rule, stage_ids: [9] }]
    })
    const wrapper = await mountModal()

    const shown = () => [...document.querySelectorAll('[data-testid="required-custom-field"] label')].map(l => l.textContent?.trim())
    expect(shown()).toEqual(['Origem'])
    expect(document.querySelector('[data-testid="show-tags"]')).not.toBeNull() // tags not required here

    // Another stage asks for its own fields: tags show up at once.
    const stage = wrapper.findAllComponents(USelect)[1]!
    stage.vm.$emit('update:modelValue', 9)
    await flushPromises()
    expect(shown()).toEqual(['Contrato'])
    expect(document.querySelector('[data-testid="show-tags"]')).toBeNull()
    stage.vm.$emit('update:modelValue', 2)
    await flushPromises()

    await type(TITLE, 'Wagner Vinicius')
    await submit()
    expect(document.body.textContent).toContain('Informe um valor válido') // 0 doesn't count as filled
    expect(document.body.textContent).toContain('Preencha este campo.')
    expect(writes).not.toHaveBeenCalled()

    await type('0,00', '1.000,00')
    const input = document.querySelector<HTMLInputElement>('[data-testid="required-custom-field"] input')!
    input.value = 'Indicação'
    input.dispatchEvent(new Event('input'))
    await flushPromises()
    await submit()
    expect(writes).toHaveBeenLastCalledWith('/companies/c1/deals', {
      method: 'POST',
      body: expect.objectContaining({ value: '1000.00', custom_fields: { origem: 'Indicação' } })
    })
  })

  it('shows the API error and stays open when saving fails', async () => {
    mockApi(vi.fn().mockRejectedValue(Object.assign(new Error('422'), {
      name: 'FetchError', status: 422, data: { detail: 'Stage does not belong to the pipeline.' }
    })))
    const wrapper = await mountModal()

    await type(TITLE, 'Projeto')
    await pick(wrapper, 1, ACME)
    await submit()

    expect(document.querySelector('[data-testid="deal-create-error"]')!.textContent).toContain('Stage does not belong to the pipeline.')
    expect(wrapper.emitted('created')).toBeUndefined()
  })
})
