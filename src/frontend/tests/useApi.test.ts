import { describe, expect, it } from 'vitest'
import { useApi } from '~/composables/useApi'

describe('useApi', () => {
  it('returns one shared client, so the single-flight refresh is app-wide', () => {
    expect(useApi()).toBe(useApi())
  })
})
