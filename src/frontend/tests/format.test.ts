import { describe, expect, it } from 'vitest'
import { formatMoney, formatPhone, parseMoney } from '~/utils/format'

describe('formatMoney', () => {
  it('formats the API decimal string as BRL', () => {
    expect(formatMoney('1234.5')).toBe('R$ 1.234,50')
  })
})

describe('parseMoney', () => {
  it.each([
    ['', '0'],
    ['1500', '1500'],
    ['2.500,75', '2500.75'],
    ['1.500', '1500'],
    ['1.234.567,8', '1234567.8'],
    ['10,5', '10.5'],
    ['R$ 99,90', '99.90'],
    ['12.5', '12.5']
  ])('reads %j as %j', (input, expected) => {
    expect(parseMoney(input)).toBe(expected)
  })

  it.each(['abc', '-10', '1,234', '10,', '1,2,3', '12345678901234'])('rejects %j', (input) => {
    expect(parseMoney(input)).toBeNull()
  })
})

describe('formatPhone', () => {
  it.each([
    ['+5511987654321', '(11) 98765-4321'],
    ['+551133334444', '(11) 3333-4444'],
    ['+14155550100', '+14155550100']
  ])('shows %j as %j', (input, expected) => {
    expect(formatPhone(input)).toBe(expected)
  })
})
