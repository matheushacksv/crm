import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import ContactPicker from '~/components/ContactPicker.vue'
import DealRequiredFieldsModal from '~/components/DealRequiredFieldsModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const DEAL = {
  id: 5,
  name: 'Implantação Wagner Vinicius',
  value: '0.00',
  stage_id: 1,
  pipeline_id: 7,
  person_id: null,
  corporation_id: 4,
  owner_id: null,
  tags: [] as { id: number }[],
  custom_fields: {} as Record<string, unknown>
}

const page = (results: unknown[]) => ({ count: results.length, next: null, previous: null, results })
const rule = (key: string, extra = {}) => ({ key, is_important: false, is_required: false, all_stages: true, stage_ids: [], ...extra })
const field = (id: number, key: string, name: string, extra = {}) =>
  ({ id, entity: 'deal', key, name, field_type: 'text', position: id, options: [], group_id: null, is_important: false, is_required: true, all_stages: true, stage_ids: [], ...extra })

let deal = DEAL
let standard = [rule('value', { is_required: true })]
let fields = [field(1, 'origem', 'Origem')]

function mockApi(patch: (body: unknown) => unknown = body => ({ ...DEAL, ...(body as object) })) {
  request.mockImplementation(async (url: string, opts?: { method?: string, body?: unknown }) => {
    if (opts?.method === 'PATCH') return patch(opts.body)
    if (opts?.method === 'POST') return { id: 12, name: 'Nova', phones: [], emails: [] }
    if (url === '/companies/c1/deals/5') return deal
    if (url === '/companies/c1/custom-fields') return page(fields)
    if (url === '/companies/c1/custom-fields/standard') return standard
    if (url === '/companies/c1/members') return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url === '/companies/c1/tags') return page([{ id: 1, name: 'VIP', color: '#FF0000' }])
    if (url === '/companies/c1/people' || url === '/companies/c1/corporations') return page([])
    throw new Error(`unexpected ${url}`)
  })
}

async function mountModal(props: { stageId?: number, pipelineId?: number } = {}) {
  const events: Record<string, unknown[][]> = { moved: [], open: [] }
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealRequiredFieldsModal, {
    'open': true,
    'dealId': 5,
    'stageId': 2,
    ...props,
    'onMoved': (...args: unknown[]) => events.moved!.push(args),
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

async function submit() {
  document.querySelector('#deal-required-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

const writes = () => request.mock.calls.filter(([, opts]) => opts?.method)

function field$(label: string) {
  const labelEl = [...document.querySelectorAll('label')].find(l => l.textContent?.trim() === label)!
  return document.getElementById(labelEl.getAttribute('for')!) as HTMLInputElement
}

const labels = () => [...document.querySelectorAll('label')].map(l => l.textContent?.trim())

describe('deal required fields modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    deal = DEAL
    standard = [rule('value', { is_required: true })]
    fields = [field(1, 'origem', 'Origem')]
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('shows only the required fields the deal leaves empty, for that stage', async () => {
    deal = { ...DEAL, custom_fields: { filled: 'x' } }
    standard = [
      rule('value', { is_required: true }),
      rule('person', { is_required: true, all_stages: false, stage_ids: [2] }),
      rule('corporation', { is_required: true }), // filled
      rule('owner', { is_required: true, all_stages: false, stage_ids: [9] }), // another stage
      rule('tags') // not required
    ]
    fields = [field(1, 'origem', 'Origem'), field(2, 'filled', 'Preenchido'), field(3, 'opcional', 'Opcional', { is_required: false })]
    mockApi()

    await mountModal()

    expect(labels()).toEqual(['Valor (R$)', 'Pessoa', 'Origem'])
    expect(document.body.textContent).toContain('Preencha os campos obrigatórios')
  })

  it('blocks saving while a shown field is empty or the value is zero', async () => {
    mockApi()
    await mountModal()

    await submit()
    expect(document.body.textContent).toContain('Informe um valor válido')
    expect(document.body.textContent).toContain('Preencha este campo.')

    await setValue(field$('Valor (R$)'), '0,00')
    await submit()
    expect(writes()).toEqual([])
  })

  it('moves the deal with one PATCH carrying only the missing fields', async () => {
    standard = [rule('value', { is_required: true }), rule('person', { is_required: true }), rule('owner', { is_required: true }), rule('tags', { is_required: true })]
    mockApi()
    const { wrapper, events } = await mountModal({ pipelineId: 8 })

    await setValue(field$('Valor (R$)'), '2.500,75')
    await setValue(field$('Origem'), 'Site')
    wrapper.findAllComponents(ContactPicker)[0]!.vm.$emit('update:modelValue', { id: null, name: 'Nova', phones: [], emails: [] })
    wrapper.findComponent({ name: 'MemberSelect' }).vm.$emit('update:modelValue', 3)
    wrapper.findComponent({ name: 'TagSelect' }).vm.$emit('update:modelValue', [1])
    await flushPromises()
    await submit()

    expect(writes()).toEqual([
      ['/companies/c1/people', { method: 'POST', body: { name: 'Nova' } }],
      ['/companies/c1/deals/5', {
        method: 'PATCH',
        body: { stage_id: 2, pipeline_id: 8, value: '2500.75', person_id: 12, owner_id: 3, tag_ids: [1], custom_fields: { origem: 'Site' } }
      }]
    ])
    expect(events.moved).toHaveLength(1)
    expect(events.open).toEqual([[false]])
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Negócio movido' }))
  })

  it('leaves the pipeline out when only the stage changes', async () => {
    standard = []
    mockApi()
    await mountModal()

    await setValue(field$('Origem'), 'Site')
    await submit()

    expect(writes()).toEqual([['/companies/c1/deals/5', { method: 'PATCH', body: { stage_id: 2, custom_fields: { origem: 'Site' } } }]])
  })

  it('shows the API error and stays open', async () => {
    standard = []
    mockApi(() => {
      throw { status: 422, data: { detail: 'Fill in the required fields for this stage: Origem' } }  
    })
    const { events } = await mountModal()

    await setValue(field$('Origem'), 'Site')
    await submit()

    expect(document.querySelector('[data-testid="required-error"]')!.textContent).toContain('Preencha os campos obrigatórios desta etapa: Origem.')
    expect(events.open).toEqual([])
    expect(events.moved).toEqual([])
  })

  it('closes on Cancelar without saving', async () => {
    mockApi()
    const { events } = await mountModal()

    const cancel = [...document.querySelectorAll('button')].find(b => b.textContent?.trim() === 'Cancelar')!
    cancel.click()
    await flushPromises()

    expect(events.open).toEqual([[false]])
    expect(writes()).toEqual([])
  })
})
