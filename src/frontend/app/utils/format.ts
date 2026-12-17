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

/** CPF as stored by the API (11 digits) read as "529.982.247-25"; anything else stays as stored. */
export function formatCpf(cpf: string): string {
  const parts = /^(\d{3})(\d{3})(\d{3})(\d{2})$/.exec(cpf)
  return parts ? `${parts[1]}.${parts[2]}.${parts[3]}-${parts[4]}` : cpf
}

/** CNPJ as stored by the API (14 characters, digits or the new alphanumeric ones) read as "12.ABC.345/01DE-35". */
export function formatCnpj(cnpj: string): string {
  const parts = /^(\w{2})(\w{3})(\w{3})(\w{4})(\d{2})$/.exec(cnpj)
  return parts ? `${parts[1]}.${parts[2]}.${parts[3]}/${parts[4]}-${parts[5]}` : cnpj
}

/** CEP "01310100" read as "01310-100". */
export function formatZip(zip: string): string {
  return /^\d{8}$/.test(zip) ? `${zip.slice(0, 5)}-${zip.slice(5)}` : zip
}

const DATE = new Intl.DateTimeFormat('pt-BR')
const RELATIVE = new Intl.RelativeTimeFormat('pt-BR', { numeric: 'auto' })
const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['year', 31_536_000], ['month', 2_592_000], ['day', 86_400], ['hour', 3_600], ['minute', 60]
]

/** API datetime as "03/12/2026". */
export function formatDate(iso: string): string {
  return DATE.format(new Date(iso))
}

/** API datetime relative to now: "há 12 dias", "ontem", "agora". */
export function timeAgo(iso: string, now = Date.now()): string {
  const seconds = (new Date(iso).getTime() - now) / 1000
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return RELATIVE.format(Math.trunc(seconds / size), unit)
  }
  return 'agora'
}

/** A site as typed ("empresa.com.br") made into a URL. */
export function websiteUrl(site: string): string {
  return /^https?:\/\//.test(site) ? site : `https://${site}`
}

/** "Av. Paulista, 1000 - sala 5 · Bela Vista · São Paulo/SP · 01310-100" */
export function formatAddress(c: { street: string, number: string, complement: string, neighborhood: string, city: string, state: string, zip_code: string }): string {
  const street = [c.street, c.number].filter(Boolean).join(', ') + (c.complement ? ` - ${c.complement}` : '')
  return [street, c.neighborhood, [c.city, c.state].filter(Boolean).join('/'), c.zip_code && formatZip(c.zip_code)]
    .filter(Boolean)
    .join(' · ')
}
