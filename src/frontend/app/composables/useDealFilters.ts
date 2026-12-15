interface FilterData {
  members: FilterMember[]
  saved: SavedFilter[]
  favorites: string[]
}

const EMPTY: FilterData = { members: [], saved: [], favorites: [] }

/**
 * What the funnel can be filtered by: the built-in filters, one per user, and the saved ones; plus the
 * user's favorites. A part that fails to load is just left out (the built-ins always work).
 */
export async function useDealFilters() {
  const api = useApi()
  const toast = useToast()
  const { company } = useCompany()
  const base = () => `/companies/${company.value!.id}`

  const { data, refresh } = await useAsyncData<FilterData>(
    'deal-filters',
    async () => {
      if (!company.value) return EMPTY
      const [members, saved, favorites] = await Promise.all([
        api.request<Page<FilterMember>>(`${base()}/members`, { query: { page_size: 100 } }).then(p => p.results, () => []),
        api.request<Page<SavedFilter>>(`${base()}/filters`, { query: { page_size: 100 } }).then(p => p.results, () => []),
        api.request<{ keys: string[] }>(`${base()}/filters/favorites`).then(r => r.keys, () => [])
      ])
      return { members, saved, favorites }
    },
    { watch: [company], default: () => EMPTY }
  )

  const groups = computed(() => ({
    users: data.value.members.map(userFilter),
    others: BUILTIN_FILTERS,
    saved: data.value.saved.map(savedFilter)
  }))

  function find(key: string): FunnelFilter | undefined {
    const { users, others, saved } = groups.value
    return [...others, ...users, ...saved].find(f => f.key === key)
  }

  const favorites = computed(() => data.value.favorites)

  async function toggleFavorite(key: string) {
    const before = data.value.favorites
    const keys = before.includes(key) ? before.filter(k => k !== key) : [...before, key]
    data.value = { ...data.value, favorites: keys } // optimistic: the star changes at once
    try {
      await api.request(`${base()}/filters/favorites`, { method: 'PUT', body: { keys } })
    }
    catch (err) {
      data.value = { ...data.value, favorites: before }
      toast.add({ title: 'Não foi possível salvar o favorito', description: apiErrorMessage(err), color: 'error' })
    }
  }

  return { groups, favorites, find, toggleFavorite, refresh }
}
