import { describe, expect, it } from 'vitest'
import { applyOrder, arrangeRows, DEFAULT_DEAL_SIDEBAR, moveKey } from '~/utils/dealSidebar'

describe('applyOrder', () => {
  it('puts the listed keys first, in the saved order', () => {
    expect(applyOrder(['a', 'b', 'c'], ['c', 'a'])).toEqual(['c', 'a', 'b'])
  })

  it('keeps the default order when nothing is saved', () => {
    expect(applyOrder(['a', 'b', 'c'], [])).toEqual(['a', 'b', 'c'])
  })

  it('ignores unknown and repeated keys', () => {
    expect(applyOrder(['a', 'b'], ['x', 'b', 'b', 'y'])).toEqual(['b', 'a'])
  })

  it('puts keys that are new after the listed ones, in default order', () => {
    expect(applyOrder(['a', 'new1', 'b', 'new2'], ['b', 'a'])).toEqual(['b', 'a', 'new1', 'new2'])
  })
})

describe('moveKey', () => {
  it('swaps with the neighbour', () => {
    expect(moveKey(['a', 'b', 'c'], 1, -1)).toEqual(['b', 'a', 'c'])
    expect(moveKey(['a', 'b', 'c'], 1, 1)).toEqual(['a', 'c', 'b'])
  })

  it('does nothing at the ends, or without changing the input', () => {
    const keys = ['a', 'b']
    expect(moveKey(keys, 0, -1)).toEqual(['a', 'b'])
    expect(moveKey(keys, 1, 1)).toEqual(['a', 'b'])
    moveKey(keys, 0, 1)
    expect(keys).toEqual(['a', 'b'])
  })
})

describe('arrangeRows', () => {
  const rows = [{ key: 'a' }, { key: 'b' }, { key: 'c' }]

  it('orders the rows and drops the hidden ones', () => {
    const layout = { sections: [], fields: { s: { order: ['c', 'ghost'], hidden: ['b'] } } }
    expect(arrangeRows(rows, layout, 's').map(r => r.key)).toEqual(['c', 'a'])
  })

  it('leaves a section without settings, or the default layout, as is', () => {
    expect(arrangeRows(rows, DEFAULT_DEAL_SIDEBAR, 's')).toEqual(rows)
  })
})
