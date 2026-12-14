import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { askNotificationPermission, useReminders } from '~/composables/useReminders'

const { request, toastAdd, toastRemove, navigate } = vi.hoisted(() => ({
  request: vi.fn(),
  toastAdd: vi.fn(),
  toastRemove: vi.fn(),
  navigate: vi.fn()
}))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd, remove: toastRemove }))
mockNuxtImport('useAuth', () => () => ({ user: ref({ id: 3, email: 'bia@acme.com', name: 'Bia' }) }))
mockNuxtImport('navigateTo', () => navigate)

const NOW = new Date(2026, 11, 14, 14, 0) // 14/12/2026 14:00, local time
const LIST = '/companies/c1/activities'

/** An ISO moment `minutes` from NOW. */
function at(minutes: number) {
  return new Date(NOW.getTime() + minutes * 60_000).toISOString()
}

function activity(id: number, remind_at: string | null) {
  return {
    id,
    type: { id: 1, name: 'Ligação', icon: 'phone' },
    subject: `Ligar ${id}`,
    due_date: '2026-12-14',
    due_time: '14:30:00',
    remind_at,
    deal_id: 5,
    deal_name: 'Implantação'
  }
}

/** The list returns `activities`; snooze and dismiss return the activity with its new remind_at. */
function serve(...activities: ReturnType<typeof activity>[]) {
  request.mockImplementation(async (url: string, opts?: { body?: { minutes: number } }) => {
    if (url === LIST) return { count: activities.length, next: null, previous: null, results: activities }
    const [, id, action] = url.match(/\/(\d+)\/(snooze|dismiss)$/)!
    return activity(Number(id), action === 'snooze' ? new Date(Date.now() + opts!.body!.minutes * 60_000).toISOString() : null)
  })
}

const notifications: FakeNotification[] = []

class FakeNotification {
  static permission: NotificationPermission = 'granted'
  static requestPermission = vi.fn()
  onclick: (() => void) | null = null
  close = vi.fn()
  constructor(public title: string, public options: NotificationOptions) {
    notifications.push(this)
  }
}

let unmount: (() => void) | undefined

/** Mounts what the layout does: `start()` takes the lock (when granted) and loads the alarms. */
async function start() {
  const wrapper = await mountSuspended(defineComponent({
    setup() {
      useReminders().start()
      return () => h('div')
    }
  }))
  unmount = () => wrapper.unmount()
  await flushPromises()
}

function popup(index = 0) {
  return toastAdd.mock.calls[index]![0]
}

function posted() {
  return request.mock.calls.filter(([, opts]) => opts?.method === 'POST').map(([url, opts]) => [url, opts.body])
}

describe('activity reminders', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(NOW)
    vi.stubGlobal('Notification', FakeNotification)
    FakeNotification.permission = 'granted'
    FakeNotification.requestPermission.mockReset()
    notifications.length = 0
    request.mockReset()
    toastAdd.mockReset()
    toastRemove.mockReset()
    navigate.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    unmount?.()
    unmount = undefined
    useCompany().company.value = null
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('loads the current user\'s alarms of the next 24 hours', async () => {
    serve()
    await start()

    expect(request).toHaveBeenCalledWith(LIST, {
      query: { owner_id: 3, done: false, remind_before: at(24 * 60), ordering: 'remind_at', page_size: 100 }
    })
  })

  it('rings at remind_at, in the app and as a system notification', async () => {
    serve(activity(1, at(15)))
    await start()

    await vi.advanceTimersByTimeAsync(15 * 60_000 - 1)
    expect(toastAdd).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)

    expect(popup()).toMatchObject({
      title: 'Lembrete: Ligar 1',
      description: 'Implantação · Hoje 14:30',
      duration: Number.POSITIVE_INFINITY
    })
    expect(popup().actions.map((a: { label: string }) => a.label)).toEqual(['Abrir negócio', 'Adiar 5 min', 'Adiar 10 min'])
    expect(notifications.map(n => [n.title, n.options.body])).toEqual([['Lembrete: Ligar 1', 'Implantação · Hoje 14:30']])
  })

  it('rings at once an alarm missed while the CRM was closed', async () => {
    serve(activity(1, at(-120)), activity(2, null))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    expect(toastAdd).toHaveBeenCalledTimes(1)
    expect(popup().title).toBe('Lembrete: Ligar 1')
  })

  it('dismisses the alarm and opens the deal', async () => {
    serve(activity(1, at(0)))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    popup().actions[0].onClick()
    await flushPromises()

    expect(posted()).toEqual([['/companies/c1/activities/1/dismiss', undefined]])
    expect(navigate).toHaveBeenCalledWith('/deals/5')
  })

  it('dismisses the alarm when the popup is closed', async () => {
    serve(activity(1, at(0)))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    popup().close.onClick()
    await flushPromises()

    expect(posted()).toEqual([['/companies/c1/activities/1/dismiss', undefined]])
  })

  it('opens the deal from the system notification', async () => {
    serve(activity(1, at(0)))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    notifications[0]!.onclick!()
    await flushPromises()

    expect(toastRemove).toHaveBeenCalledWith('reminder-1')
    expect(navigate).toHaveBeenCalledWith('/deals/5')
    expect(posted()).toEqual([['/companies/c1/activities/1/dismiss', undefined]])
  })

  it('snoozes in the backend and rings again', async () => {
    serve(activity(1, at(0)))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    popup().actions[2].onClick() // Adiar 10 min
    await flushPromises()
    expect(posted()).toEqual([['/companies/c1/activities/1/snooze', { minutes: 10 }]])

    await vi.advanceTimersByTimeAsync(10 * 60_000)
    expect(toastAdd).toHaveBeenCalledTimes(2)
  })

  it('doesn\'t ring twice while the popup is open, and again once closed unanswered', async () => {
    serve(activity(1, at(0)))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    await useReminders().reload()
    await vi.advanceTimersByTimeAsync(0)
    expect(toastAdd).toHaveBeenCalledTimes(1)

    popup()['onUpdate:open'](false) // Escape
    await useReminders().reload()
    await vi.advanceTimersByTimeAsync(0)
    expect(toastAdd).toHaveBeenCalledTimes(2)
  })

  it('reloads when the tab comes back into view', async () => {
    serve()
    await start()
    request.mockClear()

    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()

    expect(request).toHaveBeenCalledWith(LIST, expect.anything())
  })

  it('keeps the alarms when reloading fails', async () => {
    serve(activity(1, at(15)))
    await start()
    request.mockRejectedValue(new Error('offline'))
    await useReminders().reload()

    await vi.advanceTimersByTimeAsync(15 * 60_000)

    expect(toastAdd).toHaveBeenCalledTimes(1)
  })

  it('shows only the popup when notifications are not allowed', async () => {
    FakeNotification.permission = 'denied'
    serve(activity(1, at(0)))
    await start()
    await vi.advanceTimersByTimeAsync(0)

    expect(toastAdd).toHaveBeenCalledTimes(1)
    expect(notifications).toEqual([])
  })

  it('rings in one tab only: the others ask it to reload', async () => {
    // Another tab holds the lock, so this one waits.
    vi.stubGlobal('navigator', { ...navigator, locks: { request: () => new Promise(() => {}) } })
    const messages: unknown[] = []
    const ringingTab = new BroadcastChannel('crm-reminders')
    ringingTab.onmessage = event => messages.push(event.data)
    serve(activity(1, at(0)))
    await start()

    await useReminders().reload()
    await vi.waitFor(() => expect(messages).toEqual(['reload']))

    expect(request).not.toHaveBeenCalled()
    ringingTab.close()
  })

  it('asks for notification permission only once undecided', () => {
    FakeNotification.permission = 'default'
    askNotificationPermission()
    FakeNotification.permission = 'denied'
    askNotificationPermission()

    expect(FakeNotification.requestPermission).toHaveBeenCalledTimes(1)
  })
})
