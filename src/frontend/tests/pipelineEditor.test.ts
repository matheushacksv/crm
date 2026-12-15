import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp, USelect } from '#components'
import PipelineEditor from '~/components/PipelineEditor.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

const PIPELINE = {
  id: 7,
  name: 'Vendas',
  stages: [
    { id: 1, name: 'Qualificação', position: 0, rotting_days: null },
    { id: 2, name: 'Proposta', position: 1, rotting_days: 5 },
    { id: 3, name: 'Negociação', position: 2, rotting_days: null }
  ]
}

const URL = '/companies/c1/pipelines/7'

/** Answers deal counts with `deals`; every write succeeds. */
function mockApi(deals = 0) {
  request.mockImplementation((url: string, opts?: { method?: string }) => {
    if (url === '/companies/c1/deals') return { count: deals, next: null, previous: null, results: [] }
    if (url === `${URL}/duplicate`) return { ...PIPELINE, id: 9, name: 'Vendas (cópia)' }
    if (url === `${URL}/stages`) return { id: 100 }
    if (opts?.method) return {}
    throw new Error(`unexpected ${url}`)
  })
}

async function mountEditor(canDelete = true, pipeline: typeof PIPELINE | null = PIPELINE) {
  const events: Record<string, unknown[][]> = { close: [], saved: [], created: [], duplicated: [], deleted: [] }
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(PipelineEditor, {
    pipeline,
    canDelete,
    onClose: (...args: unknown[]) => events.close!.push(args),
    onSaved: (...args: unknown[]) => events.saved!.push(args),
    onCreated: (...args: unknown[]) => events.created!.push(args),
    onDuplicated: (...args: unknown[]) => events.duplicated!.push(args),
    onDeleted: (...args: unknown[]) => events.deleted!.push(args)
  }))), { attachTo: document.body })
  await flushPromises()
  return { wrapper, events }
}

const all = (testid: string) => [...document.querySelectorAll<HTMLInputElement & HTMLButtonElement>(`[data-testid="${testid}"]`)]
const one = (testid: string) => all(testid)[0]!

async function type(input: HTMLInputElement, value: string) {
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function click(button: HTMLButtonElement) {
  button.click()
  await flushPromises()
}

const writes = () => request.mock.calls.filter(([, opts]) => opts?.method)

describe('pipeline editor', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('starts from the saved pipeline and saves nothing when nothing changed', async () => {
    mockApi()
    const { events } = await mountEditor()

    expect(one('pipeline-name').value).toBe('Vendas')
    expect(all('stage-name').map(i => i.value)).toEqual(['Qualificação', 'Proposta', 'Negociação'])
    expect(all('stage-rotting').map(i => i.value)).toEqual(['', '5', ''])

    await click(one('pipeline-save'))

    expect(writes()).toEqual([])
    expect(events.close).toHaveLength(1)
    expect(events.saved).toHaveLength(1)
  })

  it('renames, sets the stagnation days and adds a stage', async () => {
    mockApi()
    await mountEditor()

    await type(one('pipeline-name'), ' Vendas B2B ')
    await type(all('stage-name')[0]!, 'Lead')
    await type(all('stage-rotting')[1]!, '')
    await type(all('stage-rotting')[2]!, '7')
    await click(one('stage-new'))
    await type(all('stage-name')[3]!, 'Fechamento')
    await type(all('stage-rotting')[3]!, '3')
    await click(one('pipeline-save'))

    expect(writes()).toEqual([
      [URL, { method: 'PATCH', body: { name: 'Vendas B2B' } }],
      [`${URL}/stages`, { method: 'POST', body: { name: 'Fechamento', rotting_days: 3 } }],
      [`${URL}/stages/1`, { method: 'PATCH', body: { name: 'Lead', rotting_days: null } }],
      [`${URL}/stages/2`, { method: 'PATCH', body: { name: 'Proposta', rotting_days: null } }],
      [`${URL}/stages/3`, { method: 'PATCH', body: { name: 'Negociação', rotting_days: 7 } }]
    ])
  })

  it('reorders the stages by dragging one onto another', async () => {
    mockApi()
    await mountEditor()
    const rows = () => all('stage-row')

    all('stage-drag')[2]!.dispatchEvent(new Event('dragstart'))
    rows()[0]!.dispatchEvent(new Event('drop'))
    await flushPromises()
    expect(all('stage-name').map(i => i.value)).toEqual(['Negociação', 'Qualificação', 'Proposta'])

    all('stage-drag')[0]!.dispatchEvent(new Event('dragstart'))
    rows()[1]!.dispatchEvent(new Event('drop'))
    await flushPromises()
    expect(all('stage-name').map(i => i.value)).toEqual(['Qualificação', 'Negociação', 'Proposta'])

    all('stage-drag')[1]!.dispatchEvent(new Event('dragstart'))
    rows()[1]!.dispatchEvent(new Event('drop'))
    await flushPromises()
    expect(all('stage-name').map(i => i.value)).toEqual(['Qualificação', 'Negociação', 'Proposta'])

    await click(one('pipeline-save'))
    expect(writes()).toEqual([[`${URL}/stages/order`, { method: 'PUT', body: { stage_ids: [1, 3, 2] } }]])
  })

  it('moves a stage with the left and right arrow keys', async () => {
    mockApi()
    await mountEditor()

    all('stage-drag')[0]!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
    all('stage-drag')[0]!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }))
    await flushPromises()
    expect(all('stage-name').map(i => i.value)).toEqual(['Qualificação', 'Proposta', 'Negociação'])

    all('stage-drag')[0]!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
    all('stage-drag')[2]!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
    await flushPromises()
    expect(all('stage-name').map(i => i.value)).toEqual(['Proposta', 'Qualificação', 'Negociação'])
  })

  it('inserts a stage between two others from the + beside a column', async () => {
    mockApi()
    await mountEditor()

    await click(all('stage-insert')[0]!)
    await type(all('stage-name')[1]!, 'Contato')
    await click(one('pipeline-save'))

    expect(writes()).toEqual([
      [`${URL}/stages`, { method: 'POST', body: { name: 'Contato', rotting_days: null } }],
      [`${URL}/stages/order`, { method: 'PUT', body: { stage_ids: [1, 100, 2, 3] } }]
    ])
  })

  it('deletes a stage without deals', async () => {
    mockApi(0)
    await mountEditor()

    await click(all('stage-delete')[1]!)

    expect(request).toHaveBeenCalledWith('/companies/c1/deals', { query: { stage_id: 2, page_size: 1 } })
    expect(all('stage-name').map(i => i.value)).toEqual(['Qualificação', 'Negociação'])
    await click(one('pipeline-save'))
    expect(writes()).toEqual([[`${URL}/stages/2`, { method: 'DELETE', query: undefined }]])
  })

  it('asks where the deals of a deleted stage go, and can undo', async () => {
    mockApi(3)
    const { wrapper } = await mountEditor()

    await click(all('stage-delete')[0]!)

    expect(one('stage-move').textContent).toContain('Mover os 3 negócios para')
    const target = wrapper.findComponent(USelect)
    expect(target.props('modelValue')).toBe(2)
    expect(target.props('items')).toEqual([{ label: 'Proposta', value: 2 }, { label: 'Negociação', value: 3 }])

    target.vm.$emit('update:modelValue', 3)
    await click(one('pipeline-save'))
    expect(writes()).toEqual([[`${URL}/stages/1`, { method: 'DELETE', query: { move_to_stage_id: 3 } }]])
  })

  it('undoes a stage deletion', async () => {
    mockApi(1)
    await mountEditor()

    await click(all('stage-delete')[0]!)
    expect(one('stage-move').textContent).toContain('Mover o 1 negócio para')
    await click([...one('stage-move').querySelectorAll('button')].find(b => b.textContent?.includes('Desfazer'))!)

    expect(all('stage-move')).toHaveLength(0)
    expect(all('stage-name')).toHaveLength(3)
  })

  it('drops a new stage without asking and keeps the last stage', async () => {
    mockApi()
    await mountEditor()

    await click(one('stage-new'))
    await click(all('stage-delete')[3]!)
    expect(all('stage-name')).toHaveLength(3)
    expect(request).not.toHaveBeenCalled()

    await click(all('stage-delete')[0]!)
    await click(all('stage-delete')[0]!)
    expect(all('stage-delete')[0]!.disabled).toBe(true)
  })

  it('refuses blank names and bad stagnation days', async () => {
    mockApi()
    await mountEditor()

    await type(all('stage-name')[0]!, '  ')
    await click(one('pipeline-save'))
    expect(one('pipeline-error').textContent).toContain('Dê um nome a cada etapa.')

    await type(all('stage-name')[0]!, 'Lead')
    await type(all('stage-rotting')[0]!, '0')
    await click(one('pipeline-save'))
    expect(one('pipeline-error').textContent).toContain('A estagnação deve ser')

    await type(all('stage-rotting')[0]!, '2')
    await type(one('pipeline-name'), '')
    await click(one('pipeline-save'))
    expect(one('pipeline-error').textContent).toContain('Dê um nome ao funil.')
    expect(writes()).toEqual([])
  })

  it('warns when saving fails and still has the page reload the pipeline', async () => {
    mockApi()
    const { events } = await mountEditor()
    request.mockRejectedValueOnce(new Error('boom'))

    await type(one('pipeline-name'), 'Outro')
    await click(one('pipeline-save'))

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível salvar o funil', color: 'error' }))
    expect(events.close).toEqual([])
    expect(events.saved).toHaveLength(1)
  })

  it('closes on cancel without saving', async () => {
    mockApi()
    const { events } = await mountEditor()

    await type(one('pipeline-name'), 'Outro')
    await click(one('pipeline-cancel'))

    expect(events.close).toHaveLength(1)
    expect(request).not.toHaveBeenCalled()
  })

  it('duplicates the pipeline', async () => {
    mockApi()
    const { events } = await mountEditor()

    await click(one('pipeline-duplicate'))

    expect(request).toHaveBeenCalledWith(`${URL}/duplicate`, { method: 'POST' })
    expect(events.duplicated).toEqual([[9]])
  })

  it('deletes an empty pipeline after a confirmation', async () => {
    mockApi(0)
    const { events } = await mountEditor()

    await click(one('pipeline-delete'))
    expect(one('pipeline-delete').textContent).toContain('Confirmar exclusão')
    expect(request).not.toHaveBeenCalled()

    await click(one('pipeline-delete'))

    expect(request).toHaveBeenCalledWith('/companies/c1/deals', { query: { pipeline_id: 7, page_size: 1 } })
    expect(writes()).toEqual([[URL, { method: 'DELETE' }]])
    expect(events.deleted).toHaveLength(1)
  })

  it('refuses to delete a pipeline with deals, or the only one', async () => {
    mockApi(2)
    await mountEditor()

    await click(one('pipeline-delete'))
    await click(one('pipeline-delete'))

    expect(one('pipeline-error').textContent).toContain('Este funil tem 2 negócios. Mova-os para outro funil antes de excluir.')
    expect(writes()).toEqual([])

    document.body.innerHTML = ''
    await mountEditor(false)
    expect(one('pipeline-delete').disabled).toBe(true)
  })

  describe('a new pipeline', () => {
    const NEW = {
      id: 12,
      name: 'Parcerias',
      stages: [11, 12, 13, 14, 15].map((id, position) => ({ id, name: `E${position}`, position, rotting_days: null }))
    }

    beforeEach(() => {
      request.mockImplementation((url: string, opts?: { method?: string }) => {
        if (url === '/companies/c1/pipelines' && opts?.method === 'POST') return NEW
        if (opts?.method) return {}
        throw new Error(`unexpected ${url}`)
      })
    })

    it('starts blank with the default stages, without duplicate or delete', async () => {
      await mountEditor(true, null)

      expect(one('pipeline-name').value).toBe('')
      expect(all('stage-name').map(i => i.value)).toEqual(['Qualificado', 'Contato feito', 'Demo agendada', 'Proposta feita', 'Negociação iniciada'])
      expect(all('pipeline-duplicate')).toEqual([])
      expect(all('pipeline-delete')).toEqual([])
    })

    it('creates nothing until it saves, then creates it with its stages and stagnation days', async () => {
      const { events } = await mountEditor(true, null)
      await click(one('pipeline-save'))
      expect(one('pipeline-error').textContent).toContain('Dê um nome ao funil.')
      expect(writes()).toEqual([])

      await type(one('pipeline-name'), ' Parcerias ')
      await type(all('stage-rotting')[1]!, '4')
      await click(all('stage-delete')[4]!)
      await click(one('pipeline-save'))

      expect(writes()).toEqual([
        ['/companies/c1/pipelines', { method: 'POST', body: { name: 'Parcerias', stages: ['Qualificado', 'Contato feito', 'Demo agendada', 'Proposta feita'] } }],
        ['/companies/c1/pipelines/12/stages/12', { method: 'PATCH', body: { rotting_days: 4 } }]
      ])
      expect(events.created).toEqual([[12]])
      expect(events.close).toHaveLength(1)
      expect(events.saved).toHaveLength(1)
    })
  })
})
