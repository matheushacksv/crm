import { $fetch } from 'ofetch'
import type { FetchOptions } from 'ofetch'

export interface TokenPair {
  access: string
  refresh: string
}

export interface ApiClientOptions {
  baseURL: string
  getAccess: () => string | null | undefined
  getRefresh: () => string | null | undefined
  setTokens: (pair: TokenPair) => void
  /** Called when the session cannot be recovered (refresh failed or missing). */
  onAuthFailure: () => void | Promise<void>
  /** Injectable for tests; defaults to ofetch's `$fetch`. */
  fetcher?: typeof $fetch
}

export type RequestOptions = FetchOptions<'json'> & {
  /** Skip the Bearer header and the 401 -> refresh -> retry logic (login, refresh, logout). */
  skipAuth?: boolean
}

/**
 * Fetch client that adds the Bearer token and, on a 401, refreshes the token pair
 * once (single-flight) and retries the original request.
 *
 * Refresh tokens rotate: the used one is blacklisted. Two parallel refreshes would
 * invalidate each other, so concurrent 401s share one in-flight refresh promise.
 */
export function createApiClient(options: ApiClientOptions) {
  const fetcher = options.fetcher ?? $fetch
  let inflightRefresh: Promise<string> | null = null

  async function doRefresh(): Promise<string> {
    const refresh = options.getRefresh()
    if (!refresh) throw new Error('No refresh token')
    const pair = await fetcher<TokenPair>('/token/refresh', {
      baseURL: options.baseURL,
      method: 'POST',
      body: { refresh }
    })
    options.setTokens({ access: pair.access, refresh: pair.refresh })
    return pair.access
  }

  function refreshOnce(): Promise<string> {
    inflightRefresh ??= doRefresh()
      .catch(async (error: unknown) => {
        await options.onAuthFailure()
        throw error
      })
      .finally(() => {
        inflightRefresh = null
      })
    return inflightRefresh
  }

  function send<T>(path: string, opts: RequestOptions, access: string | null | undefined): Promise<T> {
    const { skipAuth, headers, ...rest } = opts
    const merged = new Headers(headers as HeadersInit | undefined)
    if (!skipAuth && access) merged.set('Authorization', `Bearer ${access}`)
    return fetcher<T>(path, { ...rest, baseURL: options.baseURL, headers: merged } as FetchOptions<'json'>) as Promise<T>
  }

  async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    if (opts.skipAuth) return send<T>(path, opts, null)

    let access = options.getAccess()
    // Access cookie expired but a session may still exist: refresh before the round trip.
    if (!access && options.getRefresh()) access = await refreshOnce()

    try {
      return await send<T>(path, opts, access)
    }
    catch (error) {
      if (apiErrorStatus(error) !== 401) throw error
      // Another request may already have rotated the tokens while this one was in flight.
      const current = options.getAccess()
      const fresh = current && current !== access ? current : await refreshOnce()
      return send<T>(path, opts, fresh)
    }
  }

  /** A usable access token for non-fetch clients (the WebSocket), refreshing first when the cookie expired. */
  async function accessToken(): Promise<string | null> {
    return options.getAccess() || (options.getRefresh() ? refreshOnce() : null)
  }

  return { request, accessToken }
}
