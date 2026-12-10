const ACCESS_MAX_AGE = 60 * 15 // 15 minutes, same as the access token
const REFRESH_MAX_AGE = 60 * 60 * 24 * 7 // 7 days, same as the refresh token

/** Access/refresh tokens, persisted in cookies. */
export function useAuthTokens() {
  const base = {
    sameSite: 'strict' as const,
    secure: import.meta.client && window.location.protocol === 'https:',
    path: '/'
  }
  const access = useCookie<string | null>('crm_access', { ...base, maxAge: ACCESS_MAX_AGE, default: () => null })
  const refresh = useCookie<string | null>('crm_refresh', { ...base, maxAge: REFRESH_MAX_AGE, default: () => null })

  function setTokens(pair: TokenPair) {
    access.value = pair.access
    refresh.value = pair.refresh
  }

  function clearTokens() {
    access.value = null
    refresh.value = null
  }

  return { access, refresh, setTokens, clearTokens }
}
