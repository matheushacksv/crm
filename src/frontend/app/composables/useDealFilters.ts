interface FilterData {
  members: FilterMember[]
  saved: SavedFilter[]
  favorites: string[]
}

const EMPTY: FilterData = { members: [], saved: [], favorites: [] }

/**
 * What the kanban (or the list) can be filtered by: the built-in filters, one per user, and the saved ones of
 * that scope; plus the user's favorites. A part that fails to load is just left out (the built-ins always work).
 * Both scopes share one favorites document: the list's keys carry a `list:` prefix.
 */
export async function useDealFilters(scope: FilterScope) {
  const prefix = scope === 'list' ? 'list:' : ''
  const api = useApi()
  const toast = useToast()
  const { company } = useCompany()
  const { user } = useAuth()
  const base = () => `/companies/${company.value!.id}`

  const { data, refresh } = await useAsyncData<FilterData>(
    `deal-filters-${scope}`,
    async () => {
      if (!company.value) return EMPTY
      const [members, saved, favorites] = await Promise.all([
        api.request<Page<FilterMember>>(`${base()}/members`, { query: { page_size: 100 } }).then(p => p.results, () => []),
        api.request<Page<SavedFilter>>(`${base()}/filters`, { query: { page_size: 100, scope } }).then(p => p.results, () => []),
        api.request<{ keys: string[] }>(`${base()}/filters/favorites`).then(r => r.keys, () => [])
      ])
      return { members, saved, favorites }
    },
    { watch: [company], default: () => EMPTY }
  )

  const groups = computed(() => ({
    users: data.value.members.map(userFilter),
    others: BUILTIN_FILTERS,
    saved: data.value.saved.map(f => savedFilter(f, canChange(f)))
  }))

  // Same rule as the backend: the creator, or an owner/admin for a company-wide filter.
  function canChange(filter: SavedFilter): boolean {
    const manages = company.value?.role === 'owner' || company.value?.role === 'admin'
    return filter.owner_id === user.value?.id || (filter.visibility === 'company' && manages)
  }

  const members = computed(() => data.value.members)
  const savedById = (id: number) => data.value.saved.find(f => f.id === id) ?? null

  function find(key: string): FunnelFilter | undefined {
    const { users, others, saved } = groups.value
    return [...others, ...users, ...saved].find(f => f.key === key)
  }

  // data.favorites keeps every key (both scopes), so a PUT never drops the other scope's.
  const favorites = computed(() => data.value.favorites
    .filter(k => k.startsWith('list:') === (scope === 'list'))
    .map(k => k.slice(prefix.length)))

  async function toggleFavorite(filterKey: string) {
    const key = prefix + filterKey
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

  return { groups, favorites, members, savedById, find, toggleFavorite, refresh }
}
