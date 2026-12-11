const BRL = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

/** API money comes as a decimal string ("1234.50"). */
export function formatMoney(value: string | number): string {
  return BRL.format(Number(value))
}

/**
 * Reads money typed the Brazilian way ("2.500,75", "1.500", "1500", "R$ 10,5") into the
 * API's decimal string ("2500.75"). Empty is zero. Returns null when it isn't a valid amount.
 */
export function parseMoney(input: string): string | null {
  let text = input.replace(/R\$|\s/g, '')
  if (!text) return '0'
  if (text.includes(',')) text = text.replace(/\./g, '').replace(',', '.')
  else if (/^\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, '') // "1.500" is thousands
  return /^\d{1,13}(\.\d{1,2})?$/.test(text) ? text : null
}

/** Brazilian numbers as stored by the API ("+5511987654321") read as "(11) 98765-4321"; others stay as stored. */
export function formatPhone(number: string): string {
  const br = /^\+55(\d{2})(\d{4,5})(\d{4})$/.exec(number)
  return br ? `(${br[1]}) ${br[2]}-${br[3]}` : number
}
