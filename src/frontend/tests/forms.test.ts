import { describe, expect, it } from 'vitest'
import { preventEnterSubmit } from '~/utils/forms'

function enterOn(target: HTMLElement) {
  const event = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true, bubbles: true })
  const form = document.createElement('form')
  form.addEventListener('keydown', preventEnterSubmit)
  form.append(target)
  target.dispatchEvent(event)
  return event.defaultPrevented
}

describe('preventEnterSubmit', () => {
  it('stops Enter in a text field from submitting the form', () => {
    expect(enterOn(document.createElement('input'))).toBe(true)
  })

  it('keeps Enter on buttons, so they still work from the keyboard', () => {
    expect(enterOn(document.createElement('button'))).toBe(false)
  })
})
