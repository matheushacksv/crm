import { describe, expect, it } from 'vitest'
import { isOtherLostReason } from '~/utils/lostReasons'

describe('isOtherLostReason', () => {
  it('matches Outro/Outros in any case', () => {
    expect(['Outro', ' outros ', 'OUTRO'].map(isOtherLostReason)).toEqual([true, true, true])
    expect([undefined, '', 'Preço', 'Outra coisa'].map(isOtherLostReason)).toEqual([false, false, false, false])
  })
})
