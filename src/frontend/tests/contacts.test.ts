import { describe, expect, it } from 'vitest'
import { isValidEmail, isValidPhone } from '~/utils/contacts'

describe('isValidPhone', () => {
  it.each([
    '(11) 98765-4321',
    '11987654321',
    '(11) 3333-4444',
    '(11) 8765-4321', // old 8-digit mobile, the backend adds the 9
    '+55 11 98765-4321',
    '55 11 98765-4321',
    '011 98765-4321',
    '+1 415 555 0100'
  ])('accepts %j', (phone) => {
    expect(isValidPhone(phone)).toBe(true)
  })

  it.each([
    'abc',
    '(11) 98765-43', // too short
    '3333-4444', // no area code
    '(10) 98765-4321', // area code with a zero
    '(11) 18765-4321', // 11 digits that are not a mobile
    '(11) 1333-4444', // landline can't start with 1
    '11 9+8765-4321', // "+" in the middle
    '+123456' // foreign, too short
  ])('rejects %j', (phone) => {
    expect(isValidPhone(phone)).toBe(false)
  })
})

describe('isValidEmail', () => {
  it.each(['ana@acme.com', 'ana.lima+crm@acme.com.br', ' ana@acme.io '])('accepts %j', (email) => {
    expect(isValidEmail(email)).toBe(true)
  })

  it.each(['noasei', 'ana@', '@acme.com', 'ana@acme', 'ana@acme.c', 'ana lima@acme.com', 'ana@@acme.com'])(
    'rejects %j', (email) => {
      expect(isValidEmail(email)).toBe(false)
    })
})
