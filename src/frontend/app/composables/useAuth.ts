export interface CurrentUser {
  id: number
  email: string
  name: string | null
  joined_at: string
}

export function useAuth() {
  const config = useRuntimeConfig()
  const tokens = useAuthTokens()
  const api = useApi()
  const user = useState<CurrentUser | null>('auth-user', () => null)

  // The refresh cookie outlives the access cookie, so it marks a live session.
  const isAuthenticated = computed(() => !!tokens.refresh.value)

  async function fetchUser(): Promise<CurrentUser> {
    user.value = await api.request<CurrentUser>('/users/me')
    return user.value
  }

  async function login(email: string, password: string): Promise<void> {
    const pair = await api.request<TokenPair>('/token/pair', {
      method: 'POST',
      body: { email, password },
      skipAuth: true
    })
    tokens.setTokens({ access: pair.access, refresh: pair.refresh })
    // A new session may be another user: drop the previous one's active company.
    useCompany().company.value = null
    useCompany().companies.value = []
    try {
      await fetchUser()
    }
    catch (error) {
      tokens.clearTokens()
      throw error
    }
  }

  async function logout(): Promise<void> {
    const refresh = tokens.refresh.value
    try {
      if (refresh) {
        await $fetch('/token/blacklist', {
          baseURL: config.public.apiBase,
          method: 'POST',
          body: { refresh }
        })
      }
    }
    catch {
      // Best effort: the local session is cleared regardless.
    }
    finally {
      tokens.clearTokens()
      user.value = null
    }
  }

  return { user, isAuthenticated, login, logout, fetchUser }
}
