/** Enter in a text field would submit the form; records are saved only by clicking the button. */
export function preventEnterSubmit(event: KeyboardEvent) {
  if (event.target instanceof HTMLInputElement) event.preventDefault()
}
