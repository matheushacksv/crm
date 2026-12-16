import { describe, expect, it } from 'vitest'
import { idleDays, isRotting } from '~/utils/dealCard'

const NOW = new Date('2026-12-15T12:00:00Z')

describe('idleDays', () => {
  it('counts whole days since the latest of the deal change and its activities', () => {
    expect(idleDays({ updated_at: '2026-12-10T13:00:00Z', last_activity_updated_at: null }, NOW)).toBe(4)
    expect(idleDays({ updated_at: '2026-11-01T00:00:00Z', last_activity_updated_at: '2026-12-15T01:00:00Z' }, NOW)).toBe(0)
  })
})

describe('isRotting', () => {
  it('never rots when the stage has no stagnation days', () => {
    expect(isRotting({ updated_at: '2020-01-01T00:00:00Z', last_activity_updated_at: null }, null, NOW)).toBe(false)
  })

  it('rots after more than the stage days without a deal change', () => {
    expect(isRotting({ updated_at: '2026-12-12T11:00:00Z', last_activity_updated_at: null }, 3, NOW)).toBe(true)
    expect(isRotting({ updated_at: '2026-12-12T13:00:00Z', last_activity_updated_at: null }, 3, NOW)).toBe(false)
  })

  it('counts from the latest of the deal change and its activities', () => {
    expect(isRotting({ updated_at: '2026-11-01T00:00:00Z', last_activity_updated_at: '2026-12-14T00:00:00Z' }, 3, NOW)).toBe(false)
    expect(isRotting({ updated_at: '2026-12-14T00:00:00Z', last_activity_updated_at: '2026-11-01T00:00:00Z' }, 3, NOW)).toBe(false)
    expect(isRotting({ updated_at: '2026-11-01T00:00:00Z', last_activity_updated_at: '2026-11-02T00:00:00Z' }, 3, NOW)).toBe(true)
  })
})
