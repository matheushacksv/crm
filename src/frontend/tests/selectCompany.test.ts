import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import SelectCompanyPage from '~/pages/select-company.vue'

const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }))

mockNuxtImport('navigateTo', () => navigate)
mockNuxtImport('useRoute', () => () => ({ query: { redirect: '/deals/5' } }))

describe('select company page', () => {
  beforeEach(() => {
    navigate.mockReset()
    useCookie('crm_company').value = null
    useCompany().company.value = null
    useCompany().companies.value = [
      { id: 'c1', name: 'Acme', role: 'owner' },
      { id: 'c2', name: 'Globex', role: 'member' }
    ]
  })

  it('lists the user\'s companies with their role', async () => {
    const wrapper = await mountSuspended(SelectCompanyPage)

    expect(wrapper.findAll('[data-testid="company-option"]').map(b => b.text())).toEqual(['AcmeProprietário', 'GlobexMembro'])
  })

  it('enters the picked company and goes on to the redirect target', async () => {
    const wrapper = await mountSuspended(SelectCompanyPage)

    await wrapper.findAll('[data-testid="company-option"]')[1]!.trigger('click')

    expect(useCompany().company.value?.id).toBe('c2')
    expect(useCookie('crm_company').value).toBe('c2')
    expect(navigate).toHaveBeenCalledWith('/deals/5')
  })

  it('says when there is no company', async () => {
    useCompany().companies.value = []
    const wrapper = await mountSuspended(SelectCompanyPage)

    expect(wrapper.text()).toContain('Nenhuma empresa encontrada.')
  })
})
