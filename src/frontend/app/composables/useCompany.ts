import type { DealCardLayout } from '~/utils/dealCard'
import type { DealSidebarLayout } from '~/utils/dealSidebar'

export type Role = 'owner' | 'admin' | 'member'

export interface Company {
  id: string
  name: string
  role: Role
  deal_card?: DealCardLayout // optional: test fixtures and older API responses leave it out
  deal_sidebar?: DealSidebarLayout
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

const COOKIE_MAX_AGE = 60 * 60 * 24 * 365 // 1 year

/** The company the user is working in (every CRM page is scoped to it) and the ones they can switch to. */
export function useCompany() {
  const api = useApi()
  const company = useState<Company | null>('active-company', () => null)
  const companies = useState<Company[]>('user-companies', () => [])
  const remembered = useCookie<string | null>('crm_company', {
    sameSite: 'lax',
    maxAge: COOKIE_MAX_AGE,
    path: '/',
    default: () => null
  })

  async function loadCompany(): Promise<Company | null> {
    const page = await api.request<Page<Company>>('/companies')
    companies.value = page.results
    company.value = page.results.find(c => c.id === remembered.value) ?? page.results[0] ?? null
    return company.value
  }

  function switchCompany(id: string) {
    const next = companies.value.find(c => c.id === id)
    if (!next) return
    company.value = next
    remembered.value = next.id
  }

  return { company, companies, loadCompany, switchCompany }
}
