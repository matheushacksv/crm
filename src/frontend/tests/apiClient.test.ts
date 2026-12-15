import { beforeEach, describe, expect, it, vi } from 'vitest'

const BASE = 'http://api.test'

function unauthorized() {
  return Object.assign(new Error('401'), { name: 'FetchError', status: 401, statusCode: 401, data: { detail: 'expired' } })
}

function setup(options: { refreshFails?: boolean } = {}) {
  const tokens = { access: 'old-access', refresh: 'old-refresh' }
  const calls: Array<{ path: string, auth: string | null, body?: unknown }> = []
  let refreshCalls = 0
  const onAuthFailure = vi.fn()

  // Fake `$fetch`: protected endpoints only accept the rotated access token.
  const fetcher = vi.fn(async (path: string, opts: { headers?: Headers, body?: unknown }) => {
    const auth = opts.headers?.get('Authorization') ?? null
    calls.push({ path, auth, body: opts.body })
    await Promise.resolve()
    if (path === '/token/refresh') {
      refreshCalls++
      await new Promise(resolve => setTimeout(resolve, 5))
      if (options.refreshFails) throw unauthorized()
      return { access: 'new-access', refresh: 'new-refresh' }
    }
    if (auth !== 'Bearer new-access') throw unauthorized()
    return { ok: path }
  })

  const client = createApiClient({
    baseURL: BASE,
    getAccess: () => tokens.access,
    getRefresh: () => tokens.refresh,
    setTokens: (pair) => {
      tokens.access = pair.access
      tokens.refresh = pair.refresh
    },
    onAuthFailure,
    fetcher: fetcher as unknown as typeof $fetch
  })

  return { client, tokens, calls, onAuthFailure, refreshCalls: () => refreshCalls }
}

describe('createApiClient', () => {
  beforeEach(() => vi.clearAllMocks())

  it('sends the Bearer token', async () => {
    const { client, calls, tokens } = setup()
    tokens.access = 'new-access'
    await expect(client.request('/users/me')).resolves.toEqual({ ok: '/users/me' })
    expect(calls).toEqual([{ path: '/users/me', auth: 'Bearer new-access', body: undefined }])
  })

  it('shares ONE refresh between concurrent 401s and retries both with the new token', async () => {
    const { client, calls, tokens, refreshCalls, onAuthFailure } = setup()

    const [a, b] = await Promise.all([client.request('/a'), client.request('/b')])

    expect(a).toEqual({ ok: '/a' })
    expect(b).toEqual({ ok: '/b' })
    expect(refreshCalls()).toBe(1)
    expect(calls.filter(c => c.path === '/token/refresh')[0]?.body).toEqual({ refresh: 'old-refresh' })
    expect(tokens).toEqual({ access: 'new-access', refresh: 'new-refresh' })
    for (const path of ['/a', '/b']) {
      const attempts = calls.filter(c => c.path === path).map(c => c.auth)
      expect(attempts).toEqual(['Bearer old-access', 'Bearer new-access'])
    }
    expect(onAuthFailure).not.toHaveBeenCalled()
  })

  it('logs out and rejects both requests when the refresh fails', async () => {
    const { client, refreshCalls, onAuthFailure } = setup({ refreshFails: true })

    const results = await Promise.allSettled([client.request('/a'), client.request('/b')])

    expect(results.map(r => r.status)).toEqual(['rejected', 'rejected'])
    expect(refreshCalls()).toBe(1)
    expect(onAuthFailure).toHaveBeenCalledTimes(1)
  })

  it('does not refresh on non-401 errors', async () => {
    const { client, refreshCalls } = setup()
    const forbidden = Object.assign(new Error('403'), { status: 403 })
    const failing = createApiClient({
      baseURL: BASE,
      getAccess: () => 'x',
      getRefresh: () => 'y',
      setTokens: () => {},
      onAuthFailure: () => {},
      fetcher: vi.fn().mockRejectedValue(forbidden) as unknown as typeof $fetch
    })
    await expect(failing.request('/x')).rejects.toBe(forbidden)
    expect(refreshCalls()).toBe(0)
    expect(client).toBeDefined()
  })

  it('skipAuth sends no token and never refreshes', async () => {
    const { client, calls, refreshCalls } = setup()
    await expect(client.request('/token/pair', { method: 'POST', skipAuth: true })).rejects.toMatchObject({ status: 401 })
    expect(calls).toHaveLength(1)
    expect(calls[0]?.auth).toBeNull()
    expect(refreshCalls()).toBe(0)
  })

  it('refreshes before the request when only the refresh token is left', async () => {
    const { client, tokens, calls } = setup()
    tokens.access = ''
    await expect(client.request('/a')).resolves.toEqual({ ok: '/a' })
    expect(calls.map(c => c.path)).toEqual(['/token/refresh', '/a'])
  })

  it('fails the session when there is no refresh token to use after a 401', async () => {
    const { client, tokens, onAuthFailure } = setup()
    tokens.refresh = ''
    await expect(client.request('/a')).rejects.toThrow('No refresh token')
    expect(onAuthFailure).toHaveBeenCalledTimes(1)
  })

  it('hands out the access token, refreshing it first when only the refresh token is left', async () => {
    const { client, tokens, refreshCalls } = setup()
    await expect(client.accessToken()).resolves.toBe('old-access')
    tokens.access = ''
    await expect(client.accessToken()).resolves.toBe('new-access')
    expect(refreshCalls()).toBe(1)
    tokens.access = ''
    tokens.refresh = ''
    await expect(client.accessToken()).resolves.toBeNull()
  })
})
