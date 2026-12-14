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
