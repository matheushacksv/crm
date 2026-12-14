import type { Activity } from '~/utils/activities'

// shortcut: alarms further ahead are set by the next reload (CRM opened, tab focused or an activity saved);
// a tab left visible for a whole day without any of those misses them. Add a daily reload if that shows up.
const HORIZON = 24 * 60 * 60_000
const SNOOZE_OPTIONS = [5, 10]
const CHANNEL = 'crm-reminders'

// One set of alarms per browser: the tab holding the lock rings, the others ask it to reload.
const timers = new Map<number, ReturnType<typeof setTimeout>>()
const ringing = new Set<number>()
let leader = false
let channel: BroadcastChannel | undefined

function clearTimers() {
  for (const timer of timers.values()) clearTimeout(timer)
  timers.clear()
}

/** Asks for Windows/browser notifications; call it from a click, browsers ignore it otherwise. */
export function askNotificationPermission() {
  if ('Notification' in window && Notification.permission === 'default') void Notification.requestPermission()
}

/**
 * Alarms for the current user's activity reminders (`remind_at`): an in-app popup plus a system notification.
 * `start()` once in the layout; `reload()` after activities change.
 */
export function useReminders() {
  const api = useApi()
  const toast = useToast()
  const { user } = useAuth()
  const { company } = useCompany()

  const url = () => `/companies/${company.value!.id}/activities`

  function schedule(activity: Activity) {
    clearTimeout(timers.get(activity.id))
    timers.delete(activity.id)
    if (!activity.remind_at) return
    const delay = new Date(activity.remind_at).getTime() - Date.now()
    // A reminder missed while the CRM was closed rings at once.
    if (delay <= HORIZON) timers.set(activity.id, setTimeout(() => ring(activity), Math.max(delay, 0)))
  }

  /** Answers the alarm in the backend, so it doesn't ring again here or on another device. */
  async function answer(activity: Activity, minutes?: number) {
    ringing.delete(activity.id)
    try {
      const saved = await api.request<Activity>(`${url()}/${activity.id}/${minutes ? 'snooze' : 'dismiss'}`, {
        method: 'POST',
        body: minutes ? { minutes } : undefined
      })
      schedule(saved)
    }
    catch {
      // remind_at stays as it was: the alarm rings again on the next reload.
    }
  }

  function ring(activity: Activity) {
    timers.delete(activity.id)
    if (ringing.has(activity.id)) return
    ringing.add(activity.id)
    const id = `reminder-${activity.id}`
    const title = `Lembrete: ${activity.subject}`
    const description = `${activity.deal_name} · ${formatDue(activity.due_date, activity.due_time)}`
    const openDeal = () => {
      void answer(activity)
      void navigateTo(`/deals/${activity.deal_id}`)
    }
    toast.add({
      id,
      title,
      description,
      icon: activityIcon(activity.type.icon),
      color: 'warning',
      duration: Number.POSITIVE_INFINITY, // an alarm stays until answered
      progress: false,
      close: { onClick: () => void answer(activity) },
      // Escape or a swipe closes it unanswered: the next reload rings it again.
      'onUpdate:open': (open: boolean) => open || ringing.delete(activity.id),
      actions: [
        { label: 'Abrir negócio', onClick: openDeal },
        ...SNOOZE_OPTIONS.map(minutes => ({
          label: `Adiar ${minutes} min`,
          color: 'neutral' as const,
          variant: 'outline' as const,
          onClick: () => void answer(activity, minutes)
        }))
      ]
    })
    if ('Notification' in window && Notification.permission === 'granted') {
      const notification = new Notification(title, { body: description, tag: id })
      notification.onclick = () => {
        window.focus()
        toast.remove(id)
        openDeal()
        notification.close()
      }
    }
  }

  async function load() {
    if (!company.value || !user.value) return clearTimers()
    let activities: Activity[]
    try {
      const page = await api.request<Page<Activity>>(url(), {
        query: {
          owner_id: user.value.id,
          done: false,
          remind_before: new Date(Date.now() + HORIZON).toISOString(),
          ordering: 'remind_at',
          page_size: 100
        }
      })
      activities = page.results
    }
    catch {
      return // keeps the alarms already set; the next reload tries again
    }
    clearTimers()
    for (const activity of activities) schedule(activity)
  }

  /** Reloads the alarms in the ringing tab. */
  async function reload() {
    if (leader) return load()
    channel?.postMessage('reload')
  }

  function start() {
    const stop = new AbortController()
    channel = new BroadcastChannel(CHANNEL)
    channel.onmessage = () => leader && load() // a waiting tab doesn't pass it on: two would ping-pong
    const onVisible = () => document.visibilityState === 'visible' && reload()
    document.addEventListener('visibilitychange', onVisible)
    const stopWatch = watch([company, user], () => reload())
    const lead = () => {
      leader = true
      void load()
    }
    if (navigator.locks) {
      // Held until this tab closes; then a waiting tab takes over.
      navigator.locks.request(CHANNEL, { signal: stop.signal }, () => {
        lead()
        return new Promise<void>(resolve => stop.signal.addEventListener('abort', () => resolve()))
      }).catch(() => {}) // aborted while waiting
    }
    else {
      lead()
    }
    onBeforeUnmount(() => {
      stop.abort()
      leader = false
      channel?.close()
      channel = undefined
      document.removeEventListener('visibilitychange', onVisible)
      stopWatch()
      clearTimers()
      ringing.clear()
    })
  }

  return { start, reload }
}
