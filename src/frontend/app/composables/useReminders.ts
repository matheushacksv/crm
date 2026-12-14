import type { Activity } from '~/utils/activities'

const RELOAD_EVERY = 10 * 60_000 // picks up activities scheduled on other devices or by others
const SNOOZE_OPTIONS = [5, 10]
const RUNG_KEY = 'crm_reminders_rung'

// shortcut: alarms live in this tab only; two open tabs both ring, and a snooze is lost on reload.
const alarms = new Map<string, ReturnType<typeof setTimeout>>()
let reloader: ReturnType<typeof setInterval> | undefined

/** A reminder rings once per activity, due time and lead time: rescheduling rings again. */
function alarmKey(activity: Activity): string {
  return `${activity.id}@${activity.due_date}T${activity.due_time}-${activity.reminder_minutes}`
}

function rung(): string[] {
  try {
    return JSON.parse(localStorage.getItem(RUNG_KEY) ?? '[]')
  }
  catch {
    return []
  }
}

function markRung(key: string) {
  localStorage.setItem(RUNG_KEY, JSON.stringify([...rung(), key].slice(-200)))
}

function clearAlarms() {
  for (const timer of alarms.values()) clearTimeout(timer)
  alarms.clear()
}

/** Asks for Windows/browser notifications; call it from a click, browsers ignore it otherwise. */
export function askNotificationPermission() {
  if ('Notification' in window && Notification.permission === 'default') void Notification.requestPermission()
}

/**
 * Alarms for the current user's activity reminders: an in-app popup plus a system notification.
 * `start()` once in the layout; `reload()` after activities change.
 */
export function useReminders() {
  const api = useApi()
  const toast = useToast()
  const { user } = useAuth()
  const { company } = useCompany()

  function ring(activity: Activity, key: string) {
    alarms.delete(key)
    markRung(key)
    const title = `Lembrete: ${activity.subject}`
    const description = `${activity.deal_name} · ${formatDue(activity.due_date, activity.due_time)}`
    const openDeal = () => navigateTo(`/deals/${activity.deal_id}`)
    toast.add({
      title,
      description,
      icon: activityIcon(activity.type.icon),
      color: 'warning',
      duration: Number.POSITIVE_INFINITY, // an alarm stays until answered
      progress: false,
      actions: [
        { label: 'Abrir negócio', onClick: openDeal },
        ...SNOOZE_OPTIONS.map(minutes => ({
          label: `Adiar ${minutes} min`,
          color: 'neutral' as const,
          variant: 'outline' as const,
          onClick: () => {
            alarms.set(key, setTimeout(() => ring(activity, key), minutes * 60_000))
          }
        }))
      ]
    })
    if ('Notification' in window && Notification.permission === 'granted') {
      const notification = new Notification(title, { body: description, tag: key })
      notification.onclick = () => {
        window.focus()
        openDeal()
        notification.close()
      }
    }
  }

  async function reload() {
    if (!company.value || !user.value) return clearAlarms()
    const today = new Date()
    const tomorrow = new Date(today)
    tomorrow.setDate(today.getDate() + 1)
    let activities: Activity[]
    try {
      // Reminders ring at most an hour early, so today and tomorrow cover the next reload.
      const page = await api.request<Page<Activity>>(`/companies/${company.value.id}/activities`, {
        query: { owner_id: user.value.id, done: false, due_after: isoDate(today), due_before: isoDate(tomorrow), page_size: 100 }
      })
      activities = page.results
    }
    catch {
      return // keeps the alarms already set; the next reload tries again
    }
    clearAlarms()
    const done = rung()
    const now = Date.now()
    for (const activity of activities) {
      const at = reminderAt(activity)
      const key = alarmKey(activity)
      // Rings now when the page opens between the reminder and the activity itself.
      if (!at || done.includes(key) || at.getTime() + activity.reminder_minutes! * 60_000 <= now) continue
      alarms.set(key, setTimeout(() => ring(activity, key), Math.max(at.getTime() - now, 0)))
    }
  }

  function start() {
    void reload()
    reloader = setInterval(reload, RELOAD_EVERY)
    const stopWatch = watch([company, user], () => reload())
    onBeforeUnmount(() => {
      clearInterval(reloader)
      stopWatch()
      clearAlarms()
    })
  }

  return { start, reload }
}
