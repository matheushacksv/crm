/** A "something changed" push; `resync` is local: the connection came back and events may have been missed. */
export interface RealtimeEvent {
  kind: 'deal' | 'pipeline' | 'resync' | (string & {})
  deal_id?: number
  pipeline_id?: number
}

const RETRY_FIRST = 1_000
const RETRY_MAX = 30_000

/**
 * While the calling component is mounted, listens to the active company's events (the caller refetches over REST).
 * Reconnects with backoff, and on a new company; the access token goes as a subprotocol, never in the URL.
 */
export function useRealtime(onEvent: (event: RealtimeEvent) => void) {
  const api = useApi()
  const config = useRuntimeConfig()
  const { company } = useCompany()

  let socket: WebSocket | null = null
  let retry: ReturnType<typeof setTimeout> | undefined
  let delay = RETRY_FIRST
  let generation = 0 // bumped by disconnect: a connect still awaiting its token gives up
  let resync = false

  async function connect() {
    const current = ++generation
    const companyId = company.value?.id
    if (!companyId) return
    let token: string | null
    try {
      token = await api.accessToken()
    }
    catch {
      return // the session is gone: the API client already sent the user to /login
    }
    if (!token || current !== generation) return

    const url = new URL(`/ws/companies/${companyId}/`, config.public.apiBase)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(url, ['bearer', token])
    socket = ws
    ws.onopen = () => {
      delay = RETRY_FIRST
      if (resync) onEvent({ kind: 'resync' })
      resync = true
    }
    ws.onmessage = event => onEvent(JSON.parse(event.data) as RealtimeEvent)
    ws.onclose = () => {
      if (socket !== ws) return // closed on purpose
      socket = null
      retry = setTimeout(connect, delay)
      delay = Math.min(delay * 2, RETRY_MAX)
    }
  }

  function disconnect() {
    generation++
    clearTimeout(retry)
    const ws = socket
    socket = null
    ws?.close()
  }

  watch(() => company.value?.id, () => {
    disconnect()
    resync = false
    delay = RETRY_FIRST
    void connect()
  })
  onMounted(connect)
  onBeforeUnmount(disconnect)
}
