/**
 * One API client for the whole app. The single-flight refresh lives in the client,
 * so it must be shared: separate clients would refresh in parallel, and with rotating
 * refresh tokens the second refresh would use an already-blacklisted token.
 */
export default defineNuxtPlugin(() => {
  const config = useRuntimeConfig()
  const tokens = useAuthTokens()
  const user = useState<CurrentUser | null>('auth-user', () => null)

  const api = createApiClient({
    baseURL: config.public.apiBase,
    getAccess: () => tokens.access.value,
    getRefresh: () => tokens.refresh.value,
    setTokens: tokens.setTokens,
    onAuthFailure: async () => {
      tokens.clearTokens()
      user.value = null
      await navigateTo('/login')
    }
  })

  return { provide: { api } }
})
