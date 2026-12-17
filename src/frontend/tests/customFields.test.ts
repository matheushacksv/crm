import { describe, expect, it } from 'vitest'
import { formatMoney } from '~/utils/format'
import type { CustomField, FieldType } from '~/utils/customFields'
import { formatFieldValue, isEmptyValue } from '~/utils/customFields'

const field = (field_type: FieldType, options: { id: number, label: string }[] = []) =>
  ({ id: 1, entity: 'person', key: 'k', name: 'K', field_type, position: 0, group_id: null, options } as CustomField)

describe('isEmptyValue', () => {
  it.each([[null, true], [undefined, true], ['', true], [[], true], [0, false], [false, false], ['a', false], [[1], false]])(
    '%j -> %j', (value, expected) => expect(isEmptyValue(value)).toBe(expected)
  )
})

describe('formatFieldValue', () => {
  const options = [{ id: 1, label: 'Site' }, { id: 2, label: 'Indicação' }, { id: 3, label: 'Feira' }]

  it.each([
    ['text', 'Olá', 'Olá'],
    ['long_text', 'a\nb', 'a\nb'],
    ['number', 1234.5, '1.234,5'],
    ['money', '1500.00', formatMoney('1500.00')],
    ['date', '2026-01-05', '05/01/2026'],
    ['boolean', true, 'Sim'],
    ['boolean', false, 'Não'],
    ['single_option', 2, 'Indicação'],
    ['single_option', 99, '—'],
    ['multiple_options', [3, 99, 1], 'Site, Feira'],
    ['user', 7, 'Bia']
  ] as const)('%s %j -> %s', (type, value, expected) => {
    expect(formatFieldValue(field(type, options), value, id => (id === 7 ? 'Bia' : undefined))).toBe(expected)
  })

  it('shows a dash for empty values and unknown members', () => {
    expect(formatFieldValue(field('text'), null)).toBe('—')
    expect(formatFieldValue(field('user'), 8)).toBe('—')
  })
})
