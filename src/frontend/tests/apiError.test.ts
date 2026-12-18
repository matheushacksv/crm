import { describe, expect, it } from 'vitest'

function httpError(status: number, data?: unknown) {
  return Object.assign(new Error('fetch failed'), { name: 'FetchError', status, statusCode: status, data })
}

describe('apiErrorMessage', () => {
  it('returns a string detail', () => {
    expect(apiErrorMessage(httpError(403, { detail: 'Sem permissão.' }))).toBe('Sem permissão.')
  })

  it('joins an array of string details', () => {
    expect(apiErrorMessage(httpError(422, { detail: ['Primeiro erro.', 'Segundo erro.'] })))
      .toBe('Primeiro erro. Segundo erro.')
  })

  it('formats the Ninja 422 validation shape with the field name', () => {
    const error = httpError(422, {
      detail: [
        { type: 'value_error', loc: ['body', 'payload', 'email'], msg: 'Invalid email' },
        { type: 'missing', loc: ['body'], msg: 'Field required' }
      ]
    })
    expect(apiErrorMessage(error)).toBe('email: Invalid email Field required')
  })

  it('translates the required fields message, standard field names included', () => {
    const detail = 'Fill in the required fields for this stage: Value, Tags, Origem do lead.'
    expect(apiErrorMessage(httpError(422, { detail })))
      .toBe('Preencha os campos obrigatórios desta etapa: Valor, Etiquetas, Origem do lead.')
  })

  it('translates the lost reason messages', () => {
    expect(apiErrorMessage(httpError(409, { detail: 'There is already a lost reason with this name.' })))
      .toBe('Já existe um motivo de perda com esse nome.')
  })

  it('maps 429 to the throttling message', () => {
    expect(apiErrorMessage(httpError(429, { detail: 'Request was throttled.' })))
      .toBe('Muitas tentativas. Aguarde um minuto e tente novamente.')
  })

  it('maps network failures (no status) to a connection message', () => {
    const error = Object.assign(new Error('fetch failed'), { name: 'FetchError' })
    expect(apiErrorMessage(error)).toBe(NETWORK_MESSAGE)
    expect(apiErrorMessage(new TypeError('Failed to fetch'))).toBe(NETWORK_MESSAGE)
  })

  it('falls back for unknown shapes', () => {
    expect(apiErrorMessage(httpError(500))).toBe(UNKNOWN_MESSAGE)
    expect(apiErrorMessage(httpError(500, { detail: [] }))).toBe(UNKNOWN_MESSAGE)
    expect(apiErrorMessage(httpError(500, '<html>'))).toBe(UNKNOWN_MESSAGE)
    expect(apiErrorMessage('boom')).toBe(UNKNOWN_MESSAGE)
    expect(apiErrorMessage(null, 'custom')).toBe('custom')
    expect(apiErrorMessage(new Error('x'))).toBe(UNKNOWN_MESSAGE)
  })
})

describe('apiErrorStatus', () => {
  it('reads status or statusCode', () => {
    expect(apiErrorStatus(httpError(401))).toBe(401)
    expect(apiErrorStatus({ statusCode: 404 })).toBe(404)
    expect(apiErrorStatus('x')).toBeUndefined()
  })
})
