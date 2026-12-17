import { describe, expect, it } from 'vitest'
import { formatMoney } from '~/utils/format'
import type { CustomField, FieldType, StandardRule } from '~/utils/customFields'
import { formatFieldValue, isEmptyValue, isRequiredFieldsError, missingRequired } from '~/utils/customFields'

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

describe('isRequiredFieldsError', () => {
  it.each([
    [{ status: 422, data: { detail: 'Fill in the required fields for this stage: Valor' } }, true],
    [{ status: 422, data: { detail: 'Other' } }, false],
    [{ status: 422, data: { detail: [{ msg: 'x' }] } }, false],
    [{ status: 400, data: { detail: 'Fill in the required fields for this stage: Valor' } }, false],
    [new Error('boom'), false]
  ])('%j -> %j', (error, expected) => expect(isRequiredFieldsError(error)).toBe(expected))
})

describe('missingRequired', () => {
  const rules = (over: Partial<StandardRule>[]) => over.map(o => ({
    key: 'value', is_important: false, is_required: true, all_stages: true, stage_ids: [], ...o
  }) as StandardRule)
  const custom = (key: string, position: number, over: Partial<CustomField> = {}) =>
    ({ ...field('text'), id: position, key, name: key, position, is_required: true, all_stages: true, stage_ids: [], ...over } as CustomField)
  const deal = {
    value: '0.00', person_id: null, corporation_id: 2, owner_id: null, tags: [], custom_fields: { filled: 'x' }
  }

  it('lists empty required fields in order, standard first, custom by position', () => {
    const result = missingRequired(
      deal, 10,
      [custom('b', 2), custom('filled', 0), custom('a', 1), custom('optional', 3, { is_required: false })],
      rules([{ key: 'tags' }, { key: 'person' }, { key: 'value' }, { key: 'corporation' }, { key: 'owner', is_required: false }])
    )
    expect(result.standard).toEqual(['value', 'person', 'tags'])
    expect(result.custom.map(f => f.key)).toEqual(['a', 'b'])
  })

  it('respects the stages of a rule', () => {
    const only = { all_stages: false, stage_ids: [10] }
    const standard = rules([{ key: 'value', ...only }])
    expect(missingRequired(deal, 10, [custom('a', 1, only)], standard)).toMatchObject({ standard: ['value'], custom: [{ key: 'a' }] })
    expect(missingRequired(deal, 11, [custom('a', 1, only)], standard)).toEqual({ standard: [], custom: [] })
  })

  it('ignores filled standard fields', () => {
    const filled = { value: '10.00', person_id: 1, corporation_id: 2, owner_id: 3, tags: [{ id: 1 }], custom_fields: {} }
    expect(missingRequired(filled, 10, [], rules([{ key: 'value' }, { key: 'person' }, { key: 'tags' }])).standard).toEqual([])
  })
})
