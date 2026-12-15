import { describe, expect, it } from 'vitest'
import { activityIcon, dueStatus, formatDue, isoDate } from '~/utils/activities'

const NOW = new Date(2026, 11, 11, 14, 0) // 11/12/2026 14:00, local time

describe('activity due dates', () => {
  it('formats a date as ISO in local time', () => {
    expect(isoDate(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })

  it.each([
    ['2026-12-10', null, 'overdue'],
    ['2026-12-11', '13:59:00', 'overdue'],
    ['2026-12-11', '14:00:00', 'today'],
    ['2026-12-11', null, 'today'],
    ['2026-12-12', '08:00:00', 'later']
  ])('%s %s is %s', (date, time, status) => {
    expect(dueStatus(date, time, NOW)).toBe(status)
  })

  it.each([
    ['2026-12-11', '14:30:00', 'Hoje 14:30'],
    ['2026-12-12', null, 'Amanhã'],
    ['2026-12-10', '09:00:00', 'Ontem 09:00'],
    ['2026-12-15', '10:00:00', '15/12/2026 10:00'],
    ['2027-01-02', null, '02/01/2027']
  ])('%s %s reads "%s"', (date, time, text) => {
    expect(formatDue(date, time, NOW)).toBe(text)
  })
})

describe('activityIcon', () => {
  it('maps a type icon key to its Lucide icon', () => {
    expect(activityIcon('phone')).toBe('i-lucide-phone')
  })

  it('never shows a task as a checked box', () => {
    expect(activityIcon('square-check')).toBe('i-lucide-clipboard-list')
  })
})
