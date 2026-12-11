import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import IndexPage from '~/pages/index.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

const ACME = { id: 'c1', name: 'Acme', role: 'owner' as const }

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

describe('useCompany', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = null
  })

  it('picks the first company of the user', async () => {
    request.mockResolvedValue(page([ACME, { id: 'c2', name: 'Beta', role: 'member' }]))

    expect(await useCompany().loadCompany()).toEqual(ACME)
    expect(request).toHaveBeenCalledWith('/companies')
  })

  it('is null when the user belongs to no company', async () => {
    request.mockResolvedValue(page([]))

    expect(await useCompany().loadCompany()).toBeNull()
  })
})

describe('funnel page', () => {
  beforeEach(() => {
    request.mockReset()
    clearNuxtData('funnel-pipeline')
  })

  it('shows a column per stage of the first pipeline', async () => {
    useCompany().company.value = ACME
    request.mockResolvedValue(page([{
      id: 1,
      name: 'Vendas',
      stages: [{ id: 1, name: 'Qualificação', position: 0 }, { id: 2, name: 'Proposta', position: 1 }]
    }]))

    const wrapper = await mountSuspended(IndexPage)

    expect(request).toHaveBeenCalledWith('/companies/c1/pipelines')
    const columns = wrapper.findAll('[data-testid="stage-column"]')
    expect(columns.map(c => c.text())).toEqual(['Qualificação', 'Proposta'])
  })

  it('tells the user when there is no company', async () => {
    useCompany().company.value = null

    const wrapper = await mountSuspended(IndexPage)

    expect(wrapper.text()).toContain('Você ainda não participa de nenhuma empresa.')
    expect(request).not.toHaveBeenCalled()
  })
})
