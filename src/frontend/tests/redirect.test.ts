import { describe, expect, it } from 'vitest'

describe('safeRedirect', () => {
  it.each([
    ['/', '/'],
    ['/deals', '/deals'],
    ['/companies/1?tab=members#top', '/companies/1?tab=members#top']
  ])('accepts same-site path %s', (input, expected) => {
    expect(safeRedirect(input)).toBe(expected)
  })

  it.each([
    'https://evil.example',
    'http://evil.example/path',
    '//evil.example',
    '/\\evil.example',
    '/\t/evil.example',
    'javascript:alert(1)',
    'deals',
    ''
  ])('rejects %j', (input) => {
    expect(safeRedirect(input)).toBe('/')
  })

  it('rejects non-strings and uses the fallback', () => {
    expect(safeRedirect(undefined)).toBe('/')
    expect(safeRedirect(null, '/home')).toBe('/home')
    expect(safeRedirect(42)).toBe('/')
  })

  it('uses the first value of a repeated query param', () => {
    expect(safeRedirect(['/a', '/b'])).toBe('/a')
    expect(safeRedirect(['https://evil.example'])).toBe('/')
  })
})
