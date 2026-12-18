import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp } from '#components'
import LostReasonsPage from '~/pages/settings/company/lost-reasons.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))
mockNuxtImport('useApi', () => () => ({ request }))

const REASONS = [
  { id: 1, name: 'Preço', is_other: false },
  { id: 2, name: 'Concorrente', is_other: false },
  { id: 3, name: 'Outro', is_other: true }
]
const write = vi.fn()

async function mountPage(role = 'owner') {
  useCompany().company.value = { id: 'c1', name: 'Acme', role } as never
  clearNuxtData('settings-lost-reasons')
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(LostReasonsPage))), { attachTo: document.body })
  await flushPromises()
  return wrapper
}

const all = (testid: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${testid}"]`)]
const names = () => all('reason-name').map(el => el.textContent?.trim())
async function click(el: HTMLElement) {
  el.click()
  await flushPromises()
}
async function type(el: HTMLElement, value: string) {
  (el as HTMLInputElement).value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('lost reasons settings', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    request.mockReset()
    write.mockReset()
    request.mockImplementation(async (url: string, opts?: { method?: string }) => {
      if (opts?.method) return write(url, opts)
      return REASONS
    })
  })

  it('lists the reasons with Outro last and fixed', async () => {
    await mountPage()

    expect(names()).toEqual(['Preço', 'Concorrente', 'Outro'])
    expect(all('reason-fixed')).toHaveLength(1)
    expect(all('reason-drag')).toHaveLength(2)
    expect(all('reason-rename')).toHaveLength(2)
    expect(all('reason-delete')).toHaveLength(2)
  })

  it('adds a reason and clears the input', async () => {
    write.mockResolvedValue({ id: 4, name: 'Prazo', is_other: false })
    await mountPage()

    await type(all('reason-new')[0]!.querySelector('input') ?? all('reason-new')[0]!, 'prazo')
    await click(all('reason-add')[0]!)

    expect(write).toHaveBeenCalledWith('/companies/c1/lost-reasons', expect.objectContaining({ method: 'POST', body: { name: 'prazo' } }))
    expect((document.querySelector('input[aria-label="Novo motivo"]') as HTMLInputElement).value).toBe('')
  })

  it('renames a reason', async () => {
    write.mockResolvedValue({ id: 1, name: 'Valor', is_other: false })
    await mountPage()

    await click(all('reason-rename')[0]!)
    await type(document.querySelector('input[aria-label="Nome do motivo"]')!, 'Valor')
    await click(all('reason-save')[0]!)

    expect(write).toHaveBeenCalledWith('/companies/c1/lost-reasons/1', expect.objectContaining({ method: 'PATCH', body: { name: 'Valor' } }))
  })

  it('deletes after a confirmation', async () => {
    write.mockResolvedValue(null)
    await mountPage()

    await click(all('reason-delete')[1]!)
    expect(write).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('Confirmar exclusão')
    await click(all('reason-delete')[1]!)

    expect(write).toHaveBeenCalledWith('/companies/c1/lost-reasons/2', expect.objectContaining({ method: 'DELETE' }))
  })

  it('reorders with the arrow keys, sending every id with Outro last', async () => {
    write.mockImplementation(async (_url: string, opts: { body: { reason_ids: number[] } }) =>
      opts.body.reason_ids.map(id => REASONS.find(r => r.id === id)))
    await mountPage()

    all('reason-drag')[0]!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }))
    await flushPromises()

    expect(write).toHaveBeenCalledWith('/companies/c1/lost-reasons/order', expect.objectContaining({ method: 'PUT', body: { reason_ids: [2, 1, 3] } }))
    expect(names()).toEqual(['Concorrente', 'Preço', 'Outro'])
  })

  it('reorders by dropping a row on another', async () => {
    write.mockImplementation(async (_url: string, opts: { body: { reason_ids: number[] } }) =>
      opts.body.reason_ids.map(id => REASONS.find(r => r.id === id)))
    await mountPage()

    all('reason-drag')[1]!.dispatchEvent(new Event('dragstart', { bubbles: true }))
    all('reason')[0]!.dispatchEvent(new Event('drop', { bubbles: true, cancelable: true }))
    await flushPromises()

    expect(write).toHaveBeenCalledWith('/companies/c1/lost-reasons/order', expect.objectContaining({ body: { reason_ids: [2, 1, 3] } }))
  })

  it('is read-only for members', async () => {
    await mountPage('member')

    expect(names()).toEqual(['Preço', 'Concorrente', 'Outro'])
    for (const id of ['reason-drag', 'reason-rename', 'reason-delete', 'reason-new', 'reason-add'])
      expect(all(id)).toHaveLength(0)
  })

  it('shows an API error', async () => {
    write.mockRejectedValue(new Error('boom'))
    await mountPage()

    await type(all('reason-new')[0]!.querySelector('input') ?? all('reason-new')[0]!, 'Preço')
    await click(all('reason-add')[0]!)

    expect(all('reasons-error')).toHaveLength(1)
  })
})
