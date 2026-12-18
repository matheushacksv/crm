import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { UApp, USelectMenu } from '#components'
import DealLostModal from '~/components/DealLostModal.vue'

const { request } = vi.hoisted(() => ({ request: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))

async function mountModal() {
  const events: Record<string, unknown[][]> = { confirm: [], open: [] }
  const open = ref(false)
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(DealLostModal, {
    'open': open.value,
    'onConfirm': (...args: unknown[]) => events.confirm!.push(args),
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args)
  }))), { attachTo: document.body })
  open.value = true // opening loads the reasons
  await flushPromises()
  return { wrapper, events }
}

async function confirm() {
  document.querySelector<HTMLButtonElement>('[data-testid="lost-confirm"]')!.click()
  await flushPromises()
}

describe('deal lost modal', () => {
  beforeEach(() => {
    request.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('offers the company\'s reasons and sends the picked one with the note', async () => {
    request.mockResolvedValue([{ id: 1, name: 'Preço' }, { id: 2, name: 'Desqualificado' }])
    const { wrapper, events } = await mountModal()

    expect(request).toHaveBeenCalledWith('/companies/c1/lost-reasons')
    const select = wrapper.findComponent(USelectMenu)
    expect(select.props('items')).toEqual(['Preço', 'Desqualificado'])
    select.vm.$emit('update:modelValue', 'Desqualificado')
    const note = document.querySelector<HTMLTextAreaElement>('[data-testid="lost-note"] textarea, textarea[data-testid="lost-note"]')!
    note.value = '  Fora do perfil '
    note.dispatchEvent(new Event('input'))
    await flushPromises()
    await confirm()

    expect(events.confirm).toEqual([[{ lost_reason: 'Desqualificado', lost_note: 'Fora do perfil' }]])
    expect(events.open).toEqual([[false]])
  })

  it('asks what the reason is when it is Outro', async () => {
    request.mockResolvedValue([{ id: 1, name: 'Preço' }, { id: 8, name: 'Outro' }])
    const { wrapper, events } = await mountModal()

    expect(document.querySelector('[data-testid="lost-detail"]')).toBeNull()
    wrapper.findComponent(USelectMenu).vm.$emit('update:modelValue', 'Outro')
    await flushPromises()
    const button = document.querySelector<HTMLButtonElement>('[data-testid="lost-confirm"]')!
    expect(button.disabled).toBe(true)
    const detail = document.querySelector<HTMLInputElement>('input[data-testid="lost-detail"], [data-testid="lost-detail"] input')!
    detail.value = '  NÃO quis comprar '
    detail.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(button.disabled).toBe(false)
    await confirm()

    expect(events.confirm).toEqual([[{ lost_reason: 'Outro', lost_note: '', lost_reason_detail: 'NÃO quis comprar' }]])
  })

  it('allows no reason at all, even without the list', async () => {
    request.mockRejectedValue(new Error('boom'))
    const { events } = await mountModal()

    await confirm()

    expect(events.confirm).toEqual([[{ lost_reason: '', lost_note: '' }]])
  })
})
