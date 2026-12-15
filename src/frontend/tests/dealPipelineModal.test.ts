import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp, USelect } from '#components'
import DealPipelineModal from '~/components/DealPipelineModal.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const SALES = { id: 7, name: 'Vendas', stages: [{ id: 1, name: 'Qualificação', position: 0 }, { id: 2, name: 'Proposta', position: 1 }] }
const POST_SALE = { id: 8, name: 'Pós-venda', stages: [{ id: 10, name: 'Onboarding', position: 0 }, { id: 11, name: 'Ativo', position: 1 }] }

async function mountModal() {
  const events: Record<string, unknown[][]> = { move: [], open: [] }
  const open = ref(false)
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealPipelineModal, {
    'open': open.value,
    'pipelineId': 7,
    'stageId': 2,
    'onMove': (...args: unknown[]) => events.move!.push(args),
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args)
  }))), { attachTo: document.body })
  open.value = true // opening loads the pipelines
  await flushPromises()
  const [pipeline, stage] = wrapper.findAllComponents(USelect)
  return { wrapper, events, pipeline: pipeline!, stage: stage! }
}

async function confirm() {
  document.querySelector<HTMLButtonElement>('[data-testid="move-confirm"]')!.click()
  await flushPromises()
}

describe('deal pipeline modal', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('starts on the deal\'s pipeline and stage, and a new pipeline starts on its first stage', async () => {
    request.mockResolvedValue({ count: 2, next: null, previous: null, results: [SALES, POST_SALE] })
    const { events, pipeline, stage } = await mountModal()

    expect(request).toHaveBeenCalledWith('/companies/c1/pipelines', { query: { page_size: 100 } })
    expect(pipeline.props('modelValue')).toBe(7)
    expect(stage.props('modelValue')).toBe(2)
    expect(stage.props('items')).toEqual([{ label: 'Qualificação', value: 1 }, { label: 'Proposta', value: 2 }])

    pipeline.vm.$emit('update:modelValue', 8)
    await flushPromises()
    expect(stage.props('modelValue')).toBe(10)
    stage.vm.$emit('update:modelValue', 11)
    await flushPromises()
    await confirm()

    expect(events.move).toEqual([[{ pipeline: POST_SALE, stage_id: 11 }]])
    expect(events.open).toEqual([[false]])
  })

  it('does nothing when the deal is already there', async () => {
    request.mockResolvedValue({ count: 1, next: null, previous: null, results: [SALES] })
    const { events } = await mountModal()

    await confirm()

    expect(events.move).toEqual([])
    expect(events.open).toEqual([[false]])
  })

  it('shows why the pipelines could not load', async () => {
    request.mockRejectedValue(new Error('boom'))
    await mountModal()

    expect(document.querySelector('[data-testid="move-pipeline"]')).toBeNull()
    expect(document.querySelector('.text-error')).not.toBeNull()
  })
})
