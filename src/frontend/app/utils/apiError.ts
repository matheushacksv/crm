export const THROTTLED_MESSAGE = 'Muitas tentativas. Aguarde um minuto e tente novamente.'
export const NETWORK_MESSAGE = 'Não foi possível conectar ao servidor. Verifique sua conexão.'
export const UNKNOWN_MESSAGE = 'Ocorreu um erro inesperado. Tente novamente.'

interface ErrorLike {
  status?: number
  statusCode?: number
  data?: unknown
  response?: unknown
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/** HTTP status of a fetch error, if the server answered. */
export function apiErrorStatus(error: unknown): number | undefined {
  if (!isObject(error)) return undefined
  const { status, statusCode } = error as ErrorLike
  return status ?? statusCode
}

// Ninja 422: {"detail": [{"type", "loc": ["body", "payload", "email"], "msg"}]}
function validationItemMessage(item: unknown): string | null {
  if (typeof item === 'string') return item
  if (!isObject(item) || typeof item.msg !== 'string') return null
  const loc = Array.isArray(item.loc) ? item.loc.filter(part => typeof part === 'string' || typeof part === 'number') : []
  // Drop the generic "body"/"payload" prefix, keep the field name.
  const field = loc.filter(part => part !== 'body' && part !== 'payload').join('.')
  return field ? `${field}: ${item.msg}` : item.msg
}

// The API messages shown in Portuguese for now (deal stage moves, lost reasons); the rest awaits i18n.
const MESSAGES: Record<string, string> = {
  'There is already a lost reason with this name.': 'Já existe um motivo de perda com esse nome.',
  'Outro is reserved.': '"Outro" já existe e é fixo.',
  'The Other reason cannot be renamed or deleted.': '"Outro" não pode ser renomeado nem excluído.',
  'Describe the reason when it is Other.': 'Descreva o motivo quando for "Outro".'
}
const REQUIRED_PREFIX = 'Fill in the required fields for this stage: '
const STANDARD_FIELD_NAMES: Record<string, string> = {
  Value: 'Valor', Person: 'Pessoa', Corporation: 'Empresa', Owner: 'Responsável', Tags: 'Etiquetas'
}

function translate(detail: string): string {
  if (!detail.startsWith(REQUIRED_PREFIX)) return MESSAGES[detail] ?? detail
  const names = detail.slice(REQUIRED_PREFIX.length).replace(/\.$/, '').split(', ')
  return `Preencha os campos obrigatórios desta etapa: ${names.map(n => STANDARD_FIELD_NAMES[n] ?? n).join(', ')}.`
}

/** Human-readable (pt-BR) message for any error thrown by the API client. */
export function apiErrorMessage(error: unknown, fallback = UNKNOWN_MESSAGE): string {
  const status = apiErrorStatus(error)
  if (status === 429) return THROTTLED_MESSAGE

  if (!isObject(error)) return fallback

  if (status === undefined) {
    // ofetch network failures (FetchError) and fetch TypeErrors have no status.
    if (error instanceof TypeError || error.name === 'FetchError') return NETWORK_MESSAGE
    return fallback
  }

  const data = (error as ErrorLike).data
  if (isObject(data)) {
    const detail = data.detail
    if (typeof detail === 'string' && detail) return translate(detail)
    if (Array.isArray(detail)) {
      const messages = detail.map(validationItemMessage).filter((m): m is string => !!m)
      if (messages.length) return messages.join(' ')
    }
  }
  return fallback
}
