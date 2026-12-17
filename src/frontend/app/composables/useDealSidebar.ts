import type { InjectionKey, Ref } from 'vue'
import type { Company } from '~/composables/useCompany'
import type { DealSidebarLayout } from '~/utils/dealSidebar'

/** The deal page provides its sections, in display order; a section shows its ⋯ menu only inside the page. */
export const DEAL_SECTIONS: InjectionKey<Ref<string[]>> = Symbol('deal-sections')

/** The company's deal page layout, and saving it (owners and admins only, for everyone in the company). */
export function useDealSidebar() {
  const api = useApi()
  const toast = useToast()
  const { company } = useCompany()

  const layout = computed(() => company.value?.deal_sidebar ?? DEFAULT_DEAL_SIDEBAR)
  const canManage = computed(() => company.value?.role === 'owner' || company.value?.role === 'admin')

  /** Whether it saved; on failure a toast says why and the company keeps the old layout. */
  async function save(next: DealSidebarLayout): Promise<boolean> {
    if (!company.value) return false
    try {
      company.value = await api.request<Company>(`/companies/${company.value.id}`, { method: 'PATCH', body: { deal_sidebar: next } })
      return true
    }
    catch (error) {
      toast.add({ title: 'Não foi possível salvar o layout', description: apiErrorMessage(error), color: 'error' })
      return false
    }
  }

  return { layout, canManage, save }
}
