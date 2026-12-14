import { mockNuxtImport } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { askNotificationPermission, useReminders } from '~/composables/useReminders'

const { request, toastAdd, navigate } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn(), navigate: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useAuth', () => () => ({ user: ref({ id: 3, email: 'bia@acme.com', name: 'Bia' }) }))
mockNuxtImport('navigateTo', () => navigate)

const NOW = new Date(2026, 11, 14, 14, 0) // 14/12/2026 14:00, local time

function activity(id: number, due_time: string | null, reminder_minutes: number | null, due_date = '2026-12-14') {
  return {
    id,
    type: { id: 1, name: 'Ligação', icon: 'phone' },
    subject: `Ligar ${id}`,
    due_date,
    due_time,
    reminder_minutes,
    deal_id: 5,
    deal_name: 'Implantação'
  }
}

function serve(...activities: ReturnType<typeof activity>[]) {
  request.mockResolvedValue({ count: activities.length, next: null, previous: null, results: activities })
}

const notifications: { title: string, options: NotificationOptions }[] = []

class FakeNotification {
  static permission: NotificationPermission = 'granted'
  static requestPermission = vi.fn()
  onclick: (() => void) | null = null
  close = vi.fn()
  constructor(title: string, options: NotificationOptions) {
    notifications.push({ title, options })
  }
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
    navigate.mockReset()
    localStorage.clear()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(async () => {
    useCompany().company.value = null
    await useReminders().reload() // clears the alarms left by the test
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('loads the current user\'s pending activities of today and tomorrow', async () => {
    serve()

    await useReminders().reload()

    expect(request).toHaveBeenCalledWith('/companies/c1/activities', {
      query: { owner_id: 3, done: false, due_after: '2026-12-14', due_before: '2026-12-15', page_size: 100 }
    })
  })

  it('rings at the reminder time, in the app and as a system notification', async () => {
    serve(activity(1, '14:30:00', 15))
    await useReminders().reload()

    await vi.advanceTimersByTimeAsync(15 * 60_000 - 1)
    expect(toastAdd).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)

    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Lembrete: Ligar 1',
      description: 'Implantação · Hoje 14:30',
      duration: Number.POSITIVE_INFINITY
    }))
    expect(toastAdd.mock.calls[0]![0].actions.map((a: { label: string }) => a.label))
      .toEqual(['Abrir negócio', 'Adiar 5 min', 'Adiar 10 min'])
    expect(notifications).toEqual([{ title: 'Lembrete: Ligar 1', options: { body: 'Implantação · Hoje 14:30', tag: expect.any(String) } }])
  })

  it('opens the deal from the popup', async () => {
    serve(activity(1, '14:10:00', 10))
    await useReminders().reload()
    await vi.advanceTimersByTimeAsync(0)

    toastAdd.mock.calls[0]![0].actions[0].onClick()

    expect(navigate).toHaveBeenCalledWith('/deals/5')
  })

  it('rings again after a snooze', async () => {
    serve(activity(1, '14:10:00', 10))
    await useReminders().reload()
    await vi.advanceTimersByTimeAsync(0)
    expect(toastAdd).toHaveBeenCalledTimes(1)

    toastAdd.mock.calls[0]![0].actions[1].onClick() // Adiar 5 min
    await vi.advanceTimersByTimeAsync(5 * 60_000)

    expect(toastAdd).toHaveBeenCalledTimes(2)
  })

  it('rings at once inside the reminder window, and never twice', async () => {
    serve(activity(1, '14:05:00', 10))
    await useReminders().reload()
    await vi.advanceTimersByTimeAsync(0)
    expect(toastAdd).toHaveBeenCalledTimes(1)

    await useReminders().reload() // e.g. the page was reopened
    await vi.advanceTimersByTimeAsync(0)
    expect(toastAdd).toHaveBeenCalledTimes(1)
  })

  it('skips activities without a reminder, without a time, or already due', async () => {
    serve(activity(1, '15:00:00', null), activity(2, null, 30), activity(3, '13:59:00', 60))
    await useReminders().reload()

    await vi.advanceTimersByTimeAsync(24 * 60 * 60_000)

    expect(toastAdd).not.toHaveBeenCalled()
  })

  it('keeps the alarms when reloading fails', async () => {
    serve(activity(1, '14:30:00', 15))
    await useReminders().reload()
    request.mockRejectedValue(new Error('offline'))
    await useReminders().reload()

    await vi.advanceTimersByTimeAsync(15 * 60_000)

    expect(toastAdd).toHaveBeenCalledTimes(1)
  })

  it('shows only the popup when notifications are not allowed', async () => {
    FakeNotification.permission = 'denied'
    serve(activity(1, '14:10:00', 10))
    await useReminders().reload()
    await vi.advanceTimersByTimeAsync(0)

    expect(toastAdd).toHaveBeenCalledTimes(1)
    expect(notifications).toEqual([])
  })

  it('asks for notification permission only once undecided', () => {
    FakeNotification.permission = 'default'
    askNotificationPermission()
    FakeNotification.permission = 'denied'
    askNotificationPermission()

    expect(FakeNotification.requestPermission).toHaveBeenCalledTimes(1)
  })
})
