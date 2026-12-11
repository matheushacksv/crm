import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DealPage from '~/pages/deals/[id].vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useRoute', () => () => ({ params: { id: '5' } }))

const PIPELINE = {
  id: 7,
  name: 'Vendas',
  stages: [
    { id: 1, name: 'Qualificação', position: 0 },
    { id: 2, name: 'Proposta', position: 1 },
    { id: 3, name: 'Fechamento', position: 2 }
  ]
}

const DEAL = {
  id: 5,
  name: 'Implantação',
  value: '15000.00',
  status: 'open',
  pipeline_id: 7,
  stage_id: 2,
  person_name: 'Ana Lima',
  corporation_name: 'Acme SA',
  owner_name: 'Bia',
  created_at: '2026-12-10T12:00:00Z'
}

function mockApi(patch = vi.fn((_url: string, opts: { body: { stage_id: number } }) => ({ ...DEAL, stage_id: opts.body.stage_id }))) {
  request.mockImplementation((url: string, opts?: { method?: string, body: { stage_id: number } }) => {
    if (opts?.method === 'PATCH') return patch(url, opts)
    if (url === '/companies/c1/deals/5') return DEAL
    if (url === '/companies/c1/pipelines/7') return PIPELINE
    throw new Error(`unexpected ${url}`)
  })
  return patch
}

async function mountDeal() {
  const wrapper = await mountSuspended(DealPage)
  await flushPromises()
  return wrapper
}

function stageButtons(wrapper: Awaited<ReturnType<typeof mountSuspended>>) {
  return wrapper.find('[data-testid="stage-bar"]').findAll('button')
}

describe('deal page', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    clearNuxtData()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  it('shows the deal details and its pipeline stages, marking the current one', async () => {
    mockApi()

    const wrapper = await mountDeal()

    const text = wrapper.text()
    for (const part of ['Vendas', 'R$ 15.000,00', 'Aberto', 'Acme SA', 'Ana Lima', 'Bia', '10/12/2026']) {
      expect(text).toContain(part)
    }
    const buttons = stageButtons(wrapper)
    expect(buttons.map(b => b.text())).toEqual(['Qualificação', 'Proposta', 'Fechamento'])
    expect(buttons.map(b => b.attributes('aria-current'))).toEqual([undefined, 'step', undefined])
  })

  it('moves the deal when a stage is clicked', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[2]!.trigger('click')
    await flushPromises()

    expect(patch).toHaveBeenCalledWith('/companies/c1/deals/5', { method: 'PATCH', body: { stage_id: 3 } })
    expect(stageButtons(wrapper)[2]!.attributes('aria-current')).toBe('step')
  })

  it('ignores a click on the current stage', async () => {
    const patch = mockApi()
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[1]!.trigger('click')

    expect(patch).not.toHaveBeenCalled()
  })

  it('keeps the stage and warns when saving fails', async () => {
    mockApi(vi.fn().mockRejectedValue(new Error('boom')))
    const wrapper = await mountDeal()

    await stageButtons(wrapper)[0]!.trigger('click')
    await flushPromises()

    expect(stageButtons(wrapper)[1]!.attributes('aria-current')).toBe('step')
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Não foi possível mover o negócio', color: 'error' }))
  })
})
