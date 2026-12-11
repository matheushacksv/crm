const BRL = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

/** API money comes as a decimal string ("1234.50"). */
export function formatMoney(value: string | number): string {
  return BRL.format(Number(value))
}
