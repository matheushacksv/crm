import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import USelect from '@nuxt/ui/components/Select.vue'
import USwitch from '@nuxt/ui/components/Switch.vue'
import { UApp } from '#components'
import SettingsFieldsPage from '~/pages/settings/fields.vue'
import SettingsPage from '~/pages/settings.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const PROPOSAL = { id: 1, entity: 'deal', key: 'proposal', name: 'Data da proposta', field_type: 'date', position: 0, options: [], group_id: null, is_important: false, is_required: false, all_stages: true, stage_ids: [] }
const SOURCE = {
  id: 2, entity: 'deal', key: 'source', name: 'Origem', field_type: 'single_option', position: 1, group_id: null, is_important: true, is_required: true, all_stages: false, stage_ids: [71],
  options: [{ id: 21, label: 'Site' }, { id: 22, label: 'Indicação' }]
}

const PIPELINES = [{ id: 7, name: 'Vendas', stages: [{ id: 71, name: 'Proposta' }, { id: 72, name: 'Fechamento' }] }]
const STANDARD = [
  { key: 'value', is_important: true, is_required: true, all_stages: false, stage_ids: [72] },
  ...['person', 'corporation', 'owner', 'tags'].map(key => ({ key, is_important: false, is_required: false, all_stages: true, stage_ids: [] }))
]

const write = vi.fn()
const page = <T>(results: T[]) => ({ count: results.length, next: null, previous: null, results })

function serve(fields: object[] = [PROPOSAL, SOURCE], groups: object[] = []) {
  request.mockImplementation(async (url: string, opts?: { method?: string }) => {
    if (opts?.method) return write(url, opts)
    if (url.endsWith('/custom-field-groups')) return page(groups)
    if (url.endsWith('/pipelines')) return page(PIPELINES)
    if (url.endsWith('/custom-fields/standard')) return STANDARD
    return page(fields)
  })
}

// UCheckbox may put the test id on its button or on a wrapper.
const buttonOf = (el: HTMLElement) => el.matches('button') ? el : el.querySelector<HTMLElement>('button')!
const box = (testid: string, index: number) => buttonOf(all(testid)[index]!)
const checked = (testid: string) => all(testid).map((el) => {
  const state = buttonOf(el).getAttribute('aria-checked')
  return state === 'mixed' ? 'indeterminate' : state === 'true'
})
const switchOf = (wrapper: { findAllComponents: typeof import('@vue/test-utils').VueWrapper.prototype.findAllComponents }, testid: string) =>
  wrapper.findAllComponents(USwitch).find(s => s.vm.$attrs['data-testid'] === testid)!
const rowsOf = (testid: string) => [...document.querySelectorAll(`[data-testid="${testid}"] tbody tr`)]
  .map(tr => [...tr.querySelectorAll('td')].map(td => td.textContent?.trim()))

let mounted: { unmount: () => void } | undefined

async function mountPage() {
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(SettingsFieldsPage))), { attachTo: document.body })
  mounted = wrapper
  await flushPromises()
  return wrapper
}

const all = (testid: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)]
async function click(el: HTMLElement) {
  el.click()
  await flushPromises()
}
async function type(el: HTMLElement, value: string) {
  (el as HTMLInputElement).value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('custom fields settings', () => {
  beforeEach(() => {
    request.mockReset()
    write.mockReset()
    toastAdd.mockReset()
    serve()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    clearNuxtData('settings-fields')
    clearNuxtData('settings-deal-rules')
  })

  afterEach(() => {
    mounted?.unmount()
    document.body.innerHTML = ''
  })

  it('lists the fields of each tab', async () => {
    await mountPage()

    expect(request).toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'deal', page_size: 100 } })
    expect(request).toHaveBeenCalledWith('/companies/c1/custom-field-groups', { query: { entity: 'deal', page_size: 100 } })
    const rows = [...document.querySelectorAll('[data-testid="fields-table"] tbody tr')].map(tr =>
      [...tr.querySelectorAll('td')].slice(0, 3).map(td => td.textContent?.trim()))
    expect(rows).toEqual([['Data da proposta', 'Data', '—'], ['Origem', 'Opção única', 'Site, Indicação']])

    const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes('Pessoas'))!
    tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/companies/c1/custom-fields', { query: { entity: 'person', page_size: 100 } })
  })

  it('creates a field with options', async () => {
    const wrapper = await mountPage()

    await click(all('field-new')[0]!)
    await type(all('field-name')[0]!, ' Segmento ')
    wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'field-type')!.vm.$emit('update:modelValue', 'multiple_options')
    await flushPromises()
    await type(all('field-option')[0]!, 'Varejo')
    await click(all('field-option-add')[0]!)
    await type(all('field-option')[1]!, '  ')
    await click(all('field-save')[0]!)

    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields', {
      method: 'POST',
      body: { entity: 'deal', name: 'Segmento', field_type: 'multiple_options', group_id: null, options: ['Varejo'], is_important: false, is_required: false, all_stages: true, stage_ids: [] }
    })
  })

  it('asks for a name and an option before saving', async () => {
    const wrapper = await mountPage()
    await click(all('field-new')[0]!)

    await click(all('field-save')[0]!)
    expect(all('field-error')[0]!.textContent).toContain('Informe o nome.')

    await type(all('field-name')[0]!, 'Origem')
    wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'field-type')!.vm.$emit('update:modelValue', 'single_option')
    await flushPromises()
    await click(all('field-save')[0]!)
    expect(all('field-error')[0]!.textContent).toContain('Informe ao menos uma opção.')
    expect(write).not.toHaveBeenCalled()
  })

  it('edits a field, keeping option ids, and shows API errors', async () => {
    await mountPage()

    await click(all('field-edit')[1]!)
    await type(all('field-name')[0]!, 'Origem do lead')
    await click(all('field-option-remove')[0]!)
    await click(all('field-save')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/2', {
      method: 'PATCH',
      body: { name: 'Origem do lead', group_id: null, is_important: true, is_required: true, all_stages: false, stage_ids: [71], options: [{ id: 22, label: 'Indicação' }] }
    })

    write.mockRejectedValueOnce(Object.assign(new Error('409'), { status: 409, data: { detail: 'A field with this name already exists.' } }))
    await click(all('field-edit')[0]!)
    await click(all('field-save')[0]!)
    expect(all('field-error')[0]!.textContent).toContain('A field with this name already exists.')
    expect(write).toHaveBeenLastCalledWith('/companies/c1/custom-fields/1', { method: 'PATCH', body: { name: 'Data da proposta', group_id: null, is_important: false, is_required: false, all_stages: true, stage_ids: [] } })
  })

  it('reorders and deletes after a confirmation', async () => {
    await mountPage()
    expect(all('field-up')[0]!.hasAttribute('disabled')).toBe(true)
    expect(all('field-down')[1]!.hasAttribute('disabled')).toBe(true)

    await click(all('field-down')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/order', { method: 'PUT', body: { entity: 'deal', field_ids: [2, 1] } })

    await click(all('field-delete')[1]!)
    expect(write).toHaveBeenCalledTimes(1)
    expect(all('field-delete')[1]!.textContent).toContain('Confirmar exclusão')
    await click(all('field-delete')[1]!)
    expect(write).toHaveBeenLastCalledWith('/companies/c1/custom-fields/2', { method: 'DELETE' })
  })

  it('tells when an action fails', async () => {
    write.mockRejectedValue(new Error('boom'))
    await mountPage()

    await click(all('field-up')[1]!)

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível reordenar', color: 'error' }))
  })

  it('shows the standard fields and the deal rules', async () => {
    await mountPage()

    expect(rowsOf('standard-table').map(r => r.slice(0, 4))).toEqual([
      ['Nome', 'Texto', '—', 'Sempre'],
      ['Funil e etapa', 'Etapa', '—', 'Sempre'],
      ['Valor', 'Valor (R$)', '', 'Vendas › Fechamento'],
      ['Pessoa', 'Pessoa', '—', '—'],
      ['Empresa', 'Empresa', '—', '—'],
      ['Responsável', 'Usuário', '—', '—'],
      ['Etiquetas', 'Etiquetas', '—', '—']
    ])
    expect(document.querySelector('[data-testid="standard-table"] [aria-label="Importante"]')).not.toBeNull()
    expect(rowsOf('fields-table').map(r => r.slice(3, 6))).toEqual([['—', '—', 'Todas'], ['', 'Sim', 'Vendas › Proposta']])
    expect(all('standard-edit')).toHaveLength(5)
  })

  it('asks a standard field for its required stages, all checked at first', async () => {
    const wrapper = await mountPage()
    await click(all('standard-edit')[1]!)
    expect(all('stage-option')).toHaveLength(0)

    switchOf(wrapper, 'field-required').vm.$emit('update:modelValue', true)
    await flushPromises()
    expect(checked('stage-option')).toEqual([true, true])
    await click(box('stage-pipeline', 0))
    expect(checked('stage-option')).toEqual([false, false])
    await click(all('standard-save')[0]!)
    expect(all('standard-error')[0]!.textContent).toContain('Escolha ao menos uma etapa.')
    expect(write).not.toHaveBeenCalled()

    await click(box('stage-option', 1))
    expect(checked('stage-all')).toEqual(['indeterminate'])
    switchOf(wrapper, 'field-required').vm.$emit('update:modelValue', false)
    await flushPromises()
    switchOf(wrapper, 'field-required').vm.$emit('update:modelValue', true)
    await flushPromises()
    expect(checked('stage-option')).toEqual([true, true])
    await click(all('standard-save')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/standard/person', {
      method: 'PATCH',
      body: { is_important: false, is_required: true, all_stages: true, stage_ids: [] }
    })
  })

  it('picks where a custom deal field appears, apart from Obrigatório', async () => {
    const wrapper = await mountPage()
    await click(all('field-edit')[0]!)
    expect(checked('stage-all')).toEqual([true])

    await click(box('stage-all', 0))
    expect(checked('stage-option')).toEqual([false, false])
    await click(all('field-save')[0]!)
    expect(all('field-error')[0]!.textContent).toContain('Escolha ao menos uma etapa.')

    await click(box('stage-option', 0))
    switchOf(wrapper, 'field-required').vm.$emit('update:modelValue', true)
    await flushPromises()
    expect(checked('stage-option')).toEqual([true, false])
    await click(all('field-save')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/1', {
      method: 'PATCH',
      body: { name: 'Data da proposta', group_id: null, is_important: false, is_required: true, all_stages: false, stage_ids: [71] }
    })
  })

  it('lists the standard fields of people without rules', async () => {
    await mountPage()
    const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes('Pessoas'))!
    tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
    await flushPromises()

    expect(rowsOf('standard-table').map(r => r[0])).toContain('CPF')
    expect(document.querySelector('[data-testid="standard-table"] thead')!.textContent).not.toContain('Importante')
    expect(all('standard-edit')).toHaveLength(0)
  })

  it('sets the rules of a standard field', async () => {
    const wrapper = await mountPage()

    await click(all('standard-edit')[0]!)
    expect(checked('stage-option')).toEqual([false, true])
    expect(checked('stage-pipeline')).toEqual(['indeterminate'])
    switchOf(wrapper, 'field-important').vm.$emit('update:modelValue', false)
    await click(box('stage-option', 0))
    expect(checked('stage-pipeline')).toEqual([true])
    await click(all('standard-save')[0]!)

    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/standard/value', {
      method: 'PATCH',
      body: { is_important: false, is_required: true, all_stages: true, stage_ids: [] }
    })

    write.mockRejectedValueOnce(new Error('boom'))
    await click(all('standard-edit')[1]!)
    await click(all('standard-save')[0]!)
    expect(all('standard-error')[0]!.textContent).toContain(UNKNOWN_MESSAGE)
  })

  it('sends no rules for people fields', async () => {
    const wrapper = await mountPage()
    const tab = [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(t => t.textContent?.includes('Pessoas'))!
    tab.dispatchEvent(new MouseEvent('mousedown', { button: 0, bubbles: true }))
    await flushPromises()

    await click(all('field-new')[0]!)
    expect(wrapper.findAllComponents(USwitch).some(s => s.vm.$attrs['data-testid'] === 'field-important')).toBe(false)
    await type(all('field-name')[0]!, 'Apelido')
    await click(all('field-save')[0]!)

    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields', {
      method: 'POST',
      body: { entity: 'person', name: 'Apelido', field_type: 'text', group_id: null, options: [] }
    })
  })

  it('shows ungrouped fields first, then one block per group', async () => {
    const OFFER = { ...PROPOSAL, id: 3, key: 'offer', name: 'Oferta', position: 2, group_id: 9 }
    serve([PROPOSAL, { ...SOURCE, group_id: 9 }, OFFER], [{ id: 9, entity: 'deal', name: 'Proposta', position: 0 }, { id: 10, entity: 'deal', name: 'Vazio', position: 1 }])
    await mountPage()

    expect(rowsOf('fields-table').map(r => r[0])).toEqual(['Data da proposta'])
    expect(all('group').map(g => g.querySelector('h3')!.textContent!.replace(/\s+/g, ' ').trim())).toEqual(['Proposta (2)', 'Vazio (0)'])
    expect(rowsOf('group-table').map(r => r[0])).toEqual(['Origem', 'Oferta', 'Nenhum campo neste grupo.'])

    // Moving "Oferta" up inside its group swaps it with "Origem" in the entity's order.
    await click(all('field-up')[2]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/order', { method: 'PUT', body: { entity: 'deal', field_ids: [1, 3, 2] } })

    await click(all('group-down')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-field-groups/order', { method: 'PUT', body: { entity: 'deal', group_ids: [10, 9] } })
    expect(all('group-up')[0]!.hasAttribute('disabled')).toBe(true)

    await click(all('group-delete')[1]!)
    expect(all('group-delete')[1]!.textContent).toContain('Confirmar exclusão')
    await click(all('group-delete')[1]!)
    expect(write).toHaveBeenLastCalledWith('/companies/c1/custom-field-groups/10', { method: 'DELETE' })
  })

  it('hides the ungrouped table when every field is in a group', async () => {
    serve([{ ...PROPOSAL, group_id: 9 }], [{ id: 9, entity: 'deal', name: 'Proposta', position: 0 }])
    await mountPage()

    expect(all('fields-table')).toHaveLength(0)
    expect(rowsOf('group-table').map(r => r[0])).toEqual(['Data da proposta'])
  })

  it('creates and renames groups', async () => {
    serve([PROPOSAL], [{ id: 9, entity: 'deal', name: 'Proposta', position: 0 }])
    await mountPage()

    await click(all('group-new')[0]!)
    await click(all('group-save')[0]!)
    expect(all('group-error')[0]!.textContent).toContain('Informe o nome.')
    await type(all('group-name')[0]!, ' Onboarding ')
    await click(all('group-save')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-field-groups', { method: 'POST', body: { entity: 'deal', name: 'Onboarding' } })

    await click(all('group-rename')[0]!)
    expect((all('group-name')[0] as HTMLInputElement).value).toBe('Proposta')
    await type(all('group-name')[0]!, 'Proposta comercial')
    write.mockRejectedValueOnce(new Error('boom'))
    await click(all('group-save')[0]!)
    expect(all('group-error')[0]!.textContent).toContain(UNKNOWN_MESSAGE)
    expect(write).toHaveBeenLastCalledWith('/companies/c1/custom-field-groups/9', { method: 'PATCH', body: { name: 'Proposta comercial' } })
  })

  it('puts a field in a group and takes it out', async () => {
    serve([{ ...PROPOSAL, group_id: 9 }], [{ id: 9, entity: 'deal', name: 'Proposta', position: 0 }])
    const wrapper = await mountPage()
    const groupSelect = () => wrapper.findAllComponents(USelect).find(s => s.vm.$attrs['data-testid'] === 'field-group')!

    await click(all('field-edit')[0]!)
    expect(groupSelect().props('modelValue')).toBe(9)
    groupSelect().vm.$emit('update:modelValue', 'none')
    await flushPromises()
    await click(all('field-save')[0]!)
    expect(write).toHaveBeenCalledWith('/companies/c1/custom-fields/1', expect.objectContaining({ body: expect.objectContaining({ group_id: null }) }))

    await click(all('field-new')[0]!)
    await type(all('field-name')[0]!, 'Desconto')
    groupSelect().vm.$emit('update:modelValue', 9)
    await flushPromises()
    await click(all('field-save')[0]!)
    expect(write).toHaveBeenLastCalledWith('/companies/c1/custom-fields', expect.objectContaining({ body: expect.objectContaining({ name: 'Desconto', group_id: 9 }) }))
  })

  it('is read-only for members', async () => {
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'member' }
    await mountPage()

    expect(all('field-new')).toHaveLength(0)
    expect(all('field-edit')).toHaveLength(0)
    expect(all('standard-edit')).toHaveLength(0)
    expect(all('group-new')).toHaveLength(0)
  })

  it('shows the API error', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountPage()

    expect(document.body.textContent).toContain(UNKNOWN_MESSAGE)
  })
})

describe('settings page', () => {
  it('has a tab per section', async () => {
    const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(SettingsPage))))

    expect(wrapper.text()).toContain('Configurações')
    expect(wrapper.find('a[href="/settings/fields"]').text()).toContain('Campos personalizados')
    expect(wrapper.find('a[href="/settings/company"]').text()).toContain('Configurações da empresa')
  })
})
