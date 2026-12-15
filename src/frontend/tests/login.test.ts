import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LoginPage from '~/pages/login.vue'

const { login, navigate, loadCompany, companies } = vi.hoisted(() => ({
  login: vi.fn(),
  navigate: vi.fn(),
  loadCompany: vi.fn(),
  companies: { value: [] as { id: string }[] }
}))

mockNuxtImport('useAuth', () => () => ({ login }))
mockNuxtImport('useCompany', () => () => ({ companies, loadCompany }))
mockNuxtImport('navigateTo', () => navigate)
mockNuxtImport('useRoute', () => () => ({ query: { redirect: '/deals' } }))

function apiError(status: number, data: unknown) {
  return Object.assign(new Error(String(status)), { name: 'FetchError', status, data })
}

async function submit(wrapper: Awaited<ReturnType<typeof mountSuspended>>, email: string, password: string) {
  await wrapper.find('input[type="email"]').setValue(email)
  await wrapper.find('input[type="password"]').setValue(password)
  await wrapper.find('form').trigger('submit')
  await flushPromises()
}

describe('login page', () => {
  beforeEach(() => {
    login.mockReset()
    navigate.mockReset()
    loadCompany.mockReset().mockResolvedValue(null)
    companies.value = [{ id: 'c1' }]
  })

  it('validates required fields and e-mail format without calling the API', async () => {
    const wrapper = await mountSuspended(LoginPage)

    await submit(wrapper, '', '')
    expect(wrapper.text()).toContain('Informe o e-mail.')
    expect(wrapper.text()).toContain('Informe a senha.')

    await submit(wrapper, 'not-an-email', 'secret')
    expect(wrapper.text()).toContain('Informe um e-mail válido.')
    expect(login).not.toHaveBeenCalled()
  })

  it('shows "E-mail ou senha inválidos." on a 401', async () => {
    login.mockRejectedValue(apiError(401, { detail: 'No active account found' }))
    const wrapper = await mountSuspended(LoginPage)

    await submit(wrapper, 'ana@example.com', 'wrong')

    expect(wrapper.find('[data-testid="login-error"]').text()).toContain('E-mail ou senha inválidos.')
    expect(navigate).not.toHaveBeenCalled()
  })

  it('shows the throttling message on a 429', async () => {
    login.mockRejectedValue(apiError(429, { detail: 'throttled' }))
    const wrapper = await mountSuspended(LoginPage)

    await submit(wrapper, 'ana@example.com', 'secret')

    expect(wrapper.find('[data-testid="login-error"]').text()).toContain('Muitas tentativas')
  })

  it('logs in and navigates to the safe redirect target', async () => {
    login.mockResolvedValue(undefined)
    const wrapper = await mountSuspended(LoginPage)

    await submit(wrapper, ' ana@example.com ', 'secret')

    expect(login).toHaveBeenCalledWith('ana@example.com', 'secret')
    expect(navigate).toHaveBeenCalledWith('/deals')
    expect(wrapper.find('[data-testid="login-error"]').exists()).toBe(false)
  })

  it('asks which company to enter when the user has several', async () => {
    login.mockResolvedValue(undefined)
    companies.value = [{ id: 'c1' }, { id: 'c2' }]
    const wrapper = await mountSuspended(LoginPage)

    await submit(wrapper, 'ana@example.com', 'secret')

    expect(navigate).toHaveBeenCalledWith({ path: '/select-company', query: { redirect: '/deals' } })
  })

  it('still goes in when the companies fail to load', async () => {
    login.mockResolvedValue(undefined)
    loadCompany.mockRejectedValue(new Error('boom'))
    companies.value = []
    const wrapper = await mountSuspended(LoginPage)

    await submit(wrapper, 'ana@example.com', 'secret')

    expect(navigate).toHaveBeenCalledWith('/deals')
  })
})
