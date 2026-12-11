import type { DealCardLayout } from '~/utils/dealCard'

export type Role = 'owner' | 'admin' | 'member'

export interface Company {
  id: string
  name: string
  role: Role
  deal_card?: DealCardLayout // optional: test fixtures and older API responses leave it out
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

/**
 * The company the user is working in. Every CRM page is scoped to it.
 * shortcut: always the first company of the user; add a switcher when users belong to several.
 */
export function useCompany() {
  const api = useApi()
  const company = useState<Company | null>('active-company', () => null)

  async function loadCompany(): Promise<Company | null> {
    const page = await api.request<Page<Company>>('/companies')
    company.value = page.results[0] ?? null
    return company.value
  }

  return { company, loadCompany }
}
