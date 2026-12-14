/** An activity as the API returns it (GET /activities). */
export interface Activity {
  id: number
  type: { id: number, name: string, icon: string }
  subject: string
  due_date: string // "2026-12-11", the company's local date
  due_time: string | null // "14:30:00"; null = all day
  duration: number | null // minutes
  deal_id: number
  deal_name: string
  person_id: number | null
  person_name: string | null
  corporation_id: number | null
  corporation_name: string | null
  participants: { id: number, name: string }[]
  note: string
  priority: '' | 'low' | 'medium' | 'high'
  location: string
  reminder_minutes: number | null
  done: boolean
  done_at: string | null
  owner_id: number | null
  owner_name: string | null
  created_at: string
  updated_at: string
}

export interface ActivityType {
  id: number
  name: string
  icon: string
  position: number
  is_active: boolean
}

/** Activity type icon keys (backend `Icon` choices) are Lucide icon names. */
export function activityIcon(icon: string): string {
  return `i-lucide-${icon}`
}

export const PRIORITY_LABELS = { low: 'Baixa', medium: 'Média', high: 'Alta' } as const

export const REMINDER_OPTIONS = [60, 30, 15, 10, 5].map(minutes => ({
  value: minutes,
  label: minutes === 60 ? '1 hora antes' : `${minutes} minutos antes`
}))

export const DURATION_OPTIONS = [15, 30, 45, 60, 90, 120].map(minutes => ({
  value: minutes,
  label: minutes < 60 ? `${minutes} min` : `${minutes / 60} h`.replace('.5', ',5')
}))

export type DueStatus = 'overdue' | 'today' | 'later'

export const DUE_CLASSES: Record<DueStatus, string> = { overdue: 'text-error', today: 'text-success', later: 'text-muted' }

function pad(n: number) {
  return String(n).padStart(2, '0')
}

/** "2026-12-11" for a Date, in the browser's local time. */
export function isoDate(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/**
 * Overdue once its time passed (an all-day activity only after its day), today, or later.
 * shortcut: uses the browser's clock and time zone; fine while every user is in the company's zone.
 */
export function dueStatus(date: string, time: string | null, now = new Date()): DueStatus {
  const today = isoDate(now)
  if (date !== today) return date < today ? 'overdue' : 'later'
  if (time && time.slice(0, 5) < `${pad(now.getHours())}:${pad(now.getMinutes())}`) return 'overdue'
  return 'today'
}

/** "Hoje 14:30", "Amanhã", "Ontem 09:00", "15/12/2026 10:00". */
export function formatDue(date: string, time: string | null, now = new Date()): string {
  const day = new Date(`${date}T00:00:00`)
  const days = Math.round((day.getTime() - new Date(`${isoDate(now)}T00:00:00`).getTime()) / 86_400_000)
  const label = { [-1]: 'Ontem', 0: 'Hoje', 1: 'Amanhã' }[days] ?? day.toLocaleDateString('pt-BR')
  return time ? `${label} ${time.slice(0, 5)}` : label
}

/** When the reminder of a timed activity rings; null without a reminder or a time. */
export function reminderAt(activity: Pick<Activity, 'due_date' | 'due_time' | 'reminder_minutes'>): Date | null {
  if (!activity.due_time || !activity.reminder_minutes) return null
  const due = new Date(`${activity.due_date}T${activity.due_time}`)
  return new Date(due.getTime() - activity.reminder_minutes * 60_000)
}
