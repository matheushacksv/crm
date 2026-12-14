import { describe, expect, it } from 'vitest'
import { formatCnpj, formatCpf, formatDate, formatMoney, formatPhone, formatZip, parseMoney, timeAgo } from '~/utils/format'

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

describe('dates', () => {
  const NOW = Date.parse('2026-12-11T12:00:00Z')

  it('formats a date as dd/mm/yyyy', () => {
    expect(formatDate('2026-12-03T15:00:00Z')).toBe('03/12/2026')
  })

  it.each([
    ['2026-12-11T11:59:30Z', 'agora'],
    ['2026-12-11T11:55:00Z', 'há 5 minutos'],
    ['2026-12-11T09:00:00Z', 'há 3 horas'],
    ['2026-12-10T10:00:00Z', 'ontem'],
    ['2026-11-29T12:00:00Z', 'há 12 dias'],
    ['2026-09-01T12:00:00Z', 'há 3 meses'],
    ['2024-12-01T12:00:00Z', 'há 2 anos']
  ])('says %j was %j', (iso, expected) => {
    expect(timeAgo(iso, NOW)).toBe(expected)
  })
})

describe('formatCpf', () => {
  it('formats 11 digits and leaves anything else', () => {
    expect(formatCpf('52998224725')).toBe('529.982.247-25')
    expect(formatCpf('123')).toBe('123')
  })
})

describe('formatCnpj and formatZip', () => {
  it('formats complete values and leaves anything else', () => {
    expect(formatCnpj('11222333000181')).toBe('11.222.333/0001-81')
    expect(formatCnpj('12ABC34501DE35')).toBe('12.ABC.345/01DE-35')
    expect(formatCnpj('123')).toBe('123')
    expect(formatZip('01310100')).toBe('01310-100')
    expect(formatZip('0131')).toBe('0131')
  })
})
