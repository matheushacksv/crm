import { formatPhone } from './format'

/** Characters a phone number may be typed with: digits, spaces, "+", "(", ")", "-" and ".". */
export const PHONE_CHARS = /^[\d\s()+.-]+$/

/**
 * Brazilian numbers need the area code: (11) 98765-4321 (mobile) or (11) 3333-4444 (landline),
 * optionally with 55 / +55 in front — the same rules as the backend (app/common/phones.py).
 * Foreign numbers must start with "+" and the country code.
 */
export function isValidPhone(value: string): boolean {
  const phone = value.trim()
  if (!PHONE_CHARS.test(phone) || phone.slice(1).includes('+')) return false
  const digits = phone.replace(/\D/g, '')
  const international = phone.startsWith('+')
  if (international && !digits.startsWith('55')) return digits.length >= 7 && digits.length <= 15

  let national = international ? digits.slice(2) : digits.replace(/^0+/, '')
  if (!international && [12, 13].includes(national.length) && national.startsWith('55')) national = national.slice(2)
  if (national.slice(0, 2).includes('0')) return false // no area code has a zero
  const mobile = national.length === 11 && national[2] === '9'
  const landline = national.length === 10 && /[2-9]/.test(national[2] ?? '') // 6–9: old 8-digit mobile
  return mobile || landline
}

/** "name@domain.tld": one "@", no spaces, a dotted domain. The backend still has the final say. */
export function isValidEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)*\.[^\s@.]{2,}$/.test(value.trim())
}

/** Phone and e-mail types (backend `PhoneType` / `EmailType`) in pt-BR. */
export const PHONE_TYPE_LABELS: Record<string, string> = { mobile: 'Celular/WhatsApp', work: 'Trabalho', home: 'Casa', other: 'Outro' }
export const EMAIL_TYPE_LABELS: Record<string, string> = { work: 'Trabalho', personal: 'Pessoal', other: 'Outro' }

/** The primary phone/e-mail, or the first one. */
export function primaryContact<T extends { is_primary: boolean }>(items: T[]): T | undefined {
  return items.find(item => item.is_primary) ?? items[0]
}

/** A phone or e-mail being edited: `value` is the number (formatted) or the address. */
export interface ContactRow {
  value: string
  type: string
  is_primary: boolean
}

interface ContactPoints {
  phones: { number: string, type: string, is_primary: boolean }[]
  emails: { email: string, type: string, is_primary: boolean }[]
}

/** A person's/corporation's phones and e-mails as editable rows. */
export function toContactRows({ phones, emails }: ContactPoints) {
  return {
    phones: phones.map(p => ({ value: formatPhone(p.number), type: p.type, is_primary: p.is_primary })) as ContactRow[],
    emails: emails.map(e => ({ value: e.email, type: e.type, is_primary: e.is_primary })) as ContactRow[]
  }
}

/** Rows back to the API's lists. Blank rows are dropped; with no primary left, the backend makes the first one primary. */
export function fromContactRows(rows: { phones: ContactRow[], emails: ContactRow[] }): ContactPoints {
  const filled = (list: ContactRow[]) => list.filter(row => row.value.trim())
  return {
    phones: filled(rows.phones).map(row => ({ number: row.value.trim(), type: row.type, is_primary: row.is_primary })),
    emails: filled(rows.emails).map(row => ({ email: row.value.trim(), type: row.type, is_primary: row.is_primary }))
  }
}

/** Form errors for invalid phones/e-mails, named "phones.0", "emails.1"… like the ContactRows fields. */
export function contactRowErrors(rows: { phones?: ContactRow[], emails?: ContactRow[] }) {
  const errors: { name: string, message: string }[] = []
  rows.phones?.forEach((row, i) => {
    if (row.value.trim() && !isValidPhone(row.value)) {
      errors.push({ name: `phones.${i}`, message: 'Telefone inválido, ex.: (11) 98765-4321.' })
    }
  })
  rows.emails?.forEach((row, i) => {
    if (row.value.trim() && !isValidEmail(row.value)) {
      errors.push({ name: `emails.${i}`, message: 'E-mail inválido, ex.: nome@empresa.com.br.' })
    }
  })
  return errors
}
