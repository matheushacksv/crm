import { describe, expect, it } from 'vitest'
import { stageDays } from '~/utils/stages'

describe('stageDays', () => {
  const now = new Date('2026-12-15T12:00:00Z')

  it('counts each stage until the next entry, and the current one until now', () => {
    const days = stageDays([
      { stage_id: 1, entered_at: '2026-12-01T12:00:00Z' },
      { stage_id: 2, entered_at: '2026-12-04T18:00:00Z' },
      { stage_id: 3, entered_at: '2026-12-15T00:00:00Z' }
    ], now)
    expect([...days]).toEqual([[1, 3], [2, 10], [3, 0]])
  })

  it('adds up the time of a stage entered more than once', () => {
    const days = stageDays([
      { stage_id: 1, entered_at: '2026-12-01T12:00:00Z' },
      { stage_id: 2, entered_at: '2026-12-03T12:00:00Z' },
      { stage_id: 1, entered_at: '2026-12-04T12:00:00Z' }
    ], now)
    expect([...days]).toEqual([[1, 13], [2, 1]])
  })

  it('is empty without history', () => {
    expect(stageDays([], now).size).toBe(0)
  })
})
