import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import USelectMenu from '@nuxt/ui/components/SelectMenu.vue'
import { UApp } from '#components'
import ActivityModal from '~/components/ActivityModal.vue'
import type { Activity } from '~/utils/activities'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))
mockNuxtImport('useAuth', () => () => ({ user: ref({ id: 3, email: 'bia@acme.com', name: 'Bia' }) }))

const TYPES = [
  { id: 1, name: 'Ligação', icon: 'phone', position: 0, is_active: true },
  { id: 2, name: 'Reunião', icon: 'users', position: 1, is_active: true }
]
const MEMBERS = [{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }, { user_id: 4, email: 'caio@acme.com', name: null }]

const ACTIVITY: Activity = {
  id: 9,
  type: { id: 2, name: 'Reunião', icon: 'users' },
  subject: 'Apresentar proposta',
  due_date: '2026-12-20',
  due_time: '15:30:00',
  duration: 60,
  deal_id: 5,
  deal_name: 'Implantação',
  person_id: 1,
  person_name: 'Ana',
  corporation_id: null,
  corporation_name: null,
  participants: [{ id: 2, name: 'Carlos' }],
  note: 'Levar contrato',
  priority: 'high',
  location: 'Sala 2',
  reminder_minutes: 15,
  remind_at: '2026-12-20T18:15:00Z',
  done: false,
  done_at: null,
  owner_id: 4,
  owner_name: 'caio@acme.com',
  created_at: '2026-12-10T12:00:00Z',
  updated_at: '2026-12-10T12:00:00Z'
}

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

function mockApi(write: (url: string, opts: { method: string, body?: unknown }) => unknown = (_url, opts) => ({ ...ACTIVITY, ...(opts.body as object) })) {
  request.mockImplementation((url: string, opts?: { method?: string, body?: unknown }) => {
    if (opts?.method) return write(url, opts as { method: string, body?: unknown })
    if (url === '/companies/c1/activity-types') return page(TYPES)
    if (url === '/companies/c1/members') return page(MEMBERS)
    if (url === '/companies/c1/people') return page([])
    throw new Error(`unexpected ${url}`)
  })
}

async function mountModal(activity: Activity | null = null, dealOwnerId: number | null = null) {
  const events: Record<string, unknown[][]> = { saved: [], deleted: [], open: [] }
  const wrapper = await mountSuspended(defineComponent(() => () => h(UApp, null, () => h(ActivityModal, {
    'open': true,
    'dealId': 5,
    dealOwnerId,
    activity,
    'onSaved': (...args: unknown[]) => events.saved!.push(args),
    'onDeleted': (...args: unknown[]) => events.deleted!.push(args),
    'onUpdate:open': (...args: unknown[]) => events.open!.push(args)
  }))), { attachTo: document.body })
  await flushPromises()
  return { wrapper, events }
}

// The modal is teleported to <body>, so its fields are queried on the document.
function input(placeholder: string) {
  return document.querySelector<HTMLInputElement>(`input[placeholder="${placeholder}"]`)!
}

async function setValue(el: HTMLInputElement, value: string) {
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function submit() {
  document.querySelector('#activity-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

function writes() {
  return request.mock.calls.filter(([, opts]) => opts?.method)
}

describe('activity modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('schedules an activity for today, of the first type, owned by the current user', async () => {
    mockApi()
    const { events } = await mountModal()

    expect(document.body.textContent).toContain('Agendar atividade')
    expect(input('Ex.: Ligar para apresentar a proposta').value).toBe('Ligação')
    expect(document.querySelector('[aria-label="Ligação"]')!.getAttribute('aria-checked')).toBe('true')
    expect(document.body.textContent).not.toContain('Concluída')
    expect(document.querySelector('[data-testid="activity-delete"]')).toBeNull()

    await submit()

    expect(writes()).toEqual([['/companies/c1/activities', {
      method: 'POST',
      body: {
        type_id: 1,
        subject: 'Ligação',
        due_date: isoDate(new Date()),
        due_time: null,
        duration: null,
        owner_id: 3,
        priority: '',
        location: '',
        participant_ids: [],
        reminder_minutes: null,
        note: '',
        deal_id: 5
      }
    }]])
    expect(events.saved).toHaveLength(1)
    expect(events.open).toEqual([[false]])
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Atividade agendada' }))
  })

  it('renames the subject after the picked type until the user types one', async () => {
    mockApi()
    await mountModal()
    const subject = input('Ex.: Ligar para apresentar a proposta')

    document.querySelector<HTMLButtonElement>('[aria-label="Reunião"]')!.click()
    await flushPromises()
    expect(subject.value).toBe('Reunião')

    await setValue(subject, 'Almoço com o cliente')
    document.querySelector<HTMLButtonElement>('[aria-label="Ligação"]')!.click()
    await flushPromises()
    expect(subject.value).toBe('Almoço com o cliente')
  })

  it('requires a subject', async () => {
    mockApi()
    await mountModal()

    await setValue(input('Ex.: Ligar para apresentar a proposta'), '  ')
    await submit()

    expect(document.body.textContent).toContain('Informe o assunto.')
    expect(writes()).toEqual([])
  })

  it('links an existing activity to its deal, closing the modal', async () => {
    mockApi()
    const { events } = await mountModal(ACTIVITY)

    const link = document.querySelector<HTMLAnchorElement>('[data-testid="activity-deal"]')!
    expect(link.textContent?.trim()).toBe('Implantação')
    expect(link.getAttribute('href')).toBe('/deals/5')
    link.click()
    await flushPromises()

    expect(events.open).toEqual([[false]])
  })

  it('shows no deal link when scheduling', async () => {
    mockApi()
    await mountModal()

    expect(document.querySelector('[data-testid="activity-deal"]')).toBeNull()
  })

  it('edits someone else\'s activity, leaving their alarm out', async () => {
    mockApi()
    const { events } = await mountModal(ACTIVITY)

    expect(document.body.textContent).toContain('Editar atividade')
    expect(input('Endereço ou link da reunião').value).toBe('Sala 2')
    await setValue(input('Ex.: Ligar para apresentar a proposta'), ' Revisar proposta ')
    await submit()

    expect(writes()).toEqual([['/companies/c1/activities/9', {
      method: 'PATCH',
      body: {
        type_id: 2,
        subject: 'Revisar proposta',
        due_date: '2026-12-20',
        due_time: '15:30',
        duration: 60,
        owner_id: 4,
        priority: 'high',
        location: 'Sala 2',
        participant_ids: [2],
        note: 'Levar contrato',
        done: false
      }
    }]])
    expect(events.saved).toHaveLength(1)
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Atividade atualizada' }))
  })

  it('shows the API error and stays open', async () => {
    mockApi(() => {
      throw new Error('boom')
    })
    const { events } = await mountModal(ACTIVITY)

    await submit()

    expect(document.querySelector('[data-testid="activity-error"]')).not.toBeNull()
    expect(events.open).toEqual([])
  })

  it('deletes the activity being edited', async () => {
    mockApi(() => null)
    const { events } = await mountModal(ACTIVITY)

    document.querySelector<HTMLButtonElement>('[data-testid="activity-delete"]')!.click()
    await flushPromises()

    expect(writes()).toEqual([['/companies/c1/activities/9', { method: 'DELETE' }]])
    expect(events.deleted).toEqual([[9]])
    expect(events.open).toEqual([[false]])
  })

  it('shows the error when deleting fails', async () => {
    mockApi(() => {
      throw new Error('boom')
    })
    const { events } = await mountModal(ACTIVITY)

    document.querySelector<HTMLButtonElement>('[data-testid="activity-delete"]')!.click()
    await flushPromises()

    expect(document.querySelector('[data-testid="activity-error"]')).not.toBeNull()
    expect(events.deleted).toEqual([])
  })

  it('assigns a new activity to the deal owner, without an alarm', async () => {
    mockApi()
    await mountModal(null, 4)

    expect(document.querySelector('[data-testid="show-reminder"]')).toBeNull()
    await submit()

    const body = writes()[0]![1].body
    expect(body.owner_id).toBe(4)
    expect(body).not.toHaveProperty('reminder_minutes')
  })

  it('sets an alarm on your own activity with "+ Alarme"', async () => {
    mockApi()
    await mountModal(null, 3)
    expect(document.body.textContent).not.toContain('Sem alarme')

    await setValue(document.querySelector<HTMLInputElement>('input[type="time"]')!, '10:00')
    document.querySelector<HTMLButtonElement>('[data-testid="show-reminder"]')!.click()
    await flushPromises()
    await submit()

    expect(writes()[0]![1].body).toMatchObject({ owner_id: 3, due_time: '10:00', reminder_minutes: 15 })
  })

  it('shows the alarm of your own activity', async () => {
    mockApi()
    await mountModal({ ...ACTIVITY, owner_id: 3 })

    expect(document.querySelector('[data-testid="show-reminder"]')).toBeNull()
    await submit()

    expect(writes()[0]![1].body).toMatchObject({ owner_id: 3, reminder_minutes: 15 })
  })

  it('searches people to add as participants', async () => {
    vi.useFakeTimers()
    try {
      mockApi()
      const { wrapper } = await mountModal()
      const select = wrapper.findComponent(USelectMenu)

      select.vm.$emit('update:searchTerm', 'car')
      await vi.advanceTimersByTimeAsync(300)

      expect(request).toHaveBeenCalledWith('/companies/c1/people', { query: { search: 'car', page_size: 20 } })
    }
    finally {
      vi.useRealTimers()
    }
  })
})
