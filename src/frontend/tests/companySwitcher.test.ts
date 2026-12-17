import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import UApp from '@nuxt/ui/components/App.vue'
import USelect from '@nuxt/ui/components/Select.vue'
import { defineComponent, h } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DefaultLayout from '~/layouts/default.vue'

const { request, navigate } = vi.hoisted(() => ({ request: vi.fn(), navigate: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('navigateTo', () => navigate)
mockNuxtImport('useReminders', () => () => ({ start: vi.fn() }))
mockNuxtImport('useAuth', () => () => ({ user: ref({ id: 1, email: 'a@acme.com', name: 'Ana' }), logout: vi.fn() }))

const ACME = { id: 'c1', name: 'Acme', role: 'owner' as const }
const BETA = { id: 'c2', name: 'Beta', role: 'member' as const }

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

const COOKIE = 'crm_company'
const setCookie = (v: string) => { document.cookie = `${COOKIE}=${v}; path=/` }
const clearCookie = () => { document.cookie = `${COOKIE}=; path=/; max-age=0` }

const Shell = defineComponent(() => () => h(UApp, null, () => h(DefaultLayout)))

describe('useCompany', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = null
    clearCookie()
  })

  it('picks the remembered company when it is still in the list', async () => {
    setCookie('c2')
    request.mockResolvedValue(page([ACME, BETA]))

    expect(await useCompany().loadCompany()).toEqual(BETA)
    expect(useCompany().companies.value).toEqual([ACME, BETA])
  })

  it('falls back to the first company when the remembered one is gone', async () => {
    setCookie('gone')
    request.mockResolvedValue(page([ACME, BETA]))

    expect(await useCompany().loadCompany()).toEqual(ACME)
  })

  it('switchCompany sets the company and remembers it', async () => {
    request.mockResolvedValue(page([ACME, BETA]))
    const { loadCompany, switchCompany, company } = useCompany()
    await loadCompany()

    switchCompany('c2')
    switchCompany('nope')
    await flushPromises()

    expect(company.value).toEqual(BETA)
    expect(document.cookie).toContain('crm_company=c2')
  })
})

describe('company switcher', () => {
  beforeEach(() => {
    navigate.mockReset()
    clearCookie()
    useCompany().company.value = ACME
  })

  it('shows only the name with one company', async () => {
    useCompany().companies.value = [ACME]
    const wrapper = await mountSuspended(Shell)

    expect(wrapper.find('[data-testid="company-switcher"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Acme')
  })

  it('lists both companies and switches to the funnel', async () => {
    useCompany().companies.value = [ACME, BETA]
    const wrapper = await mountSuspended(Shell)
    const select = wrapper.findComponent(USelect)

    expect(select.exists()).toBe(true)
    expect(select.props('items')).toEqual([ACME, BETA])

    select.vm.$emit('update:modelValue', 'c1')
    await flushPromises()
    expect(navigate).not.toHaveBeenCalled()

    select.vm.$emit('update:modelValue', 'c2')
    await flushPromises()
    expect(useCompany().company.value).toEqual(BETA)
    expect(navigate).toHaveBeenCalledWith('/')
  })
})

describe('settings link', () => {
  it('shows Configurações only to owners and admins', async () => {
    useCompany().companies.value = [ACME]
    useCompany().company.value = ACME
    const wrapper = await mountSuspended(Shell)
    expect(wrapper.find('a[href="/settings/fields"]').text()).toContain('Configurações')

    useCompany().company.value = BETA
    await flushPromises()
    expect(wrapper.find('a[href="/settings/fields"]').exists()).toBe(false)
  })
})
