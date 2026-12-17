import { STATE_ITEMS } from './dealFilters'

/** Enter in a text field would submit the form; records are saved only by clicking the button. */
export function preventEnterSubmit(event: KeyboardEvent) {
  if (event.target instanceof HTMLInputElement) event.preventDefault()
}

/** USelect can't hold '' as an item value: "no state" is 'none' and is sent as ''. */
export const NO_STATE = 'none'
export const STATE_CHOICES = [{ value: NO_STATE, label: '—' }, ...STATE_ITEMS]

export const ZIP_ERROR = 'CEP inválido, ex.: 01310-100.'

/** Blank or 8 digits: the backend keeps only the digits of the CEP and wants all 8. */
export function isValidZip(zip: string): boolean {
  const digits = zip.replace(/\D/g, '')
  return !digits || digits.length === 8
}

export const sameValue = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)
