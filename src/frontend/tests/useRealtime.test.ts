import { enableAutoUnmount, flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { defineComponent, h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { RealtimeEvent } from '~/composables/useRealtime'

enableAutoUnmount(afterEach)

const { accessToken } = vi.hoisted(() => ({ accessToken: vi.fn() }))
mockNuxtImport('useApi', () => () => ({ accessToken }))

class FakeSocket {
  static all: FakeSocket[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  closed = false
  constructor(public url: URL, public protocols: string[]) {
    FakeSocket.all.push(this)
  }

  close() {
    this.closed = true
    this.onclose?.()
  }
}

const events: RealtimeEvent[] = []
const Listener = defineComponent(() => {
  useRealtime(event => events.push(event))
  return () => h('div')
})

async function listen() {
  const wrapper = await mountSuspended(Listener)
  await flushPromises()
  return wrapper
}

const last = () => FakeSocket.all.at(-1)!

describe('useRealtime', () => {
  beforeEach(() => {
    FakeSocket.all = []
    events.length = 0
    accessToken.mockReset().mockResolvedValue('tok')
    vi.stubGlobal('WebSocket', FakeSocket)
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'member' }
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('opens the company socket with the token as a subprotocol and passes its events on', async () => {
    await listen()

    expect(String(last().url)).toBe('ws://localhost:8000/ws/companies/c1/')
    expect(last().protocols).toEqual(['bearer', 'tok'])
    last().onopen!()
    last().onmessage!({ data: '{"kind":"deal","deal_id":3}' })
    expect(events).toEqual([{ kind: 'deal', deal_id: 3 }])
  })

  it('reconnects after a drop, then asks for a resync', async () => {
    vi.useFakeTimers()
    await listen()
    last().onopen!()

    last().onclose!() // the server went away
    await vi.advanceTimersByTimeAsync(1_000)
    expect(FakeSocket.all).toHaveLength(2)
    last().onopen!()

    expect(events).toEqual([{ kind: 'resync' }])
  })

  it('backs off while the server stays down', async () => {
    vi.useFakeTimers()
    await listen()

    last().onclose!()
    await vi.advanceTimersByTimeAsync(1_000)
    last().onclose!()
    await vi.advanceTimersByTimeAsync(1_000)
    expect(FakeSocket.all).toHaveLength(2) // the second retry waits 2s
    await vi.advanceTimersByTimeAsync(1_000)
    expect(FakeSocket.all).toHaveLength(3)
  })

  it('moves to the new company without a resync, and closes for good on unmount', async () => {
    vi.useFakeTimers()
    const wrapper = await listen()
    const first = last()
    first.onopen!()

    useCompany().company.value = { id: 'c2', name: 'Beta', role: 'member' }
    await flushPromises()
    expect(first.closed).toBe(true)
    expect(String(last().url)).toBe('ws://localhost:8000/ws/companies/c2/')
    last().onopen!()
    expect(events).toEqual([])

    wrapper.unmount()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(last().closed).toBe(true)
    expect(FakeSocket.all).toHaveLength(2)
  })

  it('does not connect without a session or a company', async () => {
    accessToken.mockResolvedValue(null)
    await listen()
    accessToken.mockRejectedValue(new Error('No refresh token'))
    await listen()
    useCompany().company.value = null
    await listen()

    expect(FakeSocket.all).toEqual([])
  })
})
