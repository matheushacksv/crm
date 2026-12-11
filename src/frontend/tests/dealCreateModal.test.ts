import { flushPromises } from '@vue/test-utils'
import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ContactPicker from '~/components/ContactPicker.vue'
import DealCreateModal from '~/components/DealCreateModal.vue'

const { request, toastAdd } = vi.hoisted(() => ({ request: vi.fn(), toastAdd: vi.fn() }))

mockNuxtImport('useApi', () => () => ({ request }))
mockNuxtImport('useToast', () => () => ({ add: toastAdd }))

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

const PIPELINES = [
  { id: 7, name: 'Vendas', stages: [{ id: 1, name: 'Qualificação' }, { id: 2, name: 'Proposta' }] },
  { id: 8, name: 'Pós-venda', stages: [{ id: 9, name: 'Onboarding' }] }
]

/** GET lookups answer with fixtures; POSTs go to `posts`, which can be overridden. */
function mockApi(posts = vi.fn((url: string) => (url.endsWith('/people') ? { id: 42 } : { id: 100 }))) {
  request.mockImplementation((url: string, opts?: { method?: string }) => {
    if (opts?.method === 'POST') return posts(url, opts)
    if (url.endsWith('/pipelines')) return page(PIPELINES)
    if (url.endsWith('/members')) return page([{ user_id: 3, email: 'bia@acme.com', name: 'Bia' }])
    if (url.endsWith('/tags')) return page([{ id: 5, name: 'Quente' }])
    return page([]) // contact searches
  })
  return posts
}

type Wrapper = Awaited<ReturnType<typeof mountSuspended>>

async function mountModal(): Promise<Wrapper> {
  const wrapper = await mountSuspended(DealCreateModal, {
    props: { open: true, pipelineId: 7, stageId: 2 },
    attachTo: document.body
  })
  await flushPromises()
  return wrapper
}

// The modal is teleported to <body>, so its fields are queried on the document.
function input(placeholder: string) {
  return document.querySelector<HTMLInputElement>(`input[placeholder="${placeholder}"]`)!
}

async function type(placeholder: string, value: string) {
  const el = input(placeholder)
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function pick(wrapper: Wrapper, index: 0 | 1, value: { id: number | null, name: string }) {
  wrapper.findAllComponents(ContactPicker)[index]!.vm.$emit('update:modelValue', value)
  await flushPromises()
}

async function submit() {
  document.querySelector('#deal-create-form')!.dispatchEvent(new Event('submit'))
  await flushPromises()
}

describe('deal create modal', () => {
  beforeEach(() => {
    request.mockReset()
    toastAdd.mockReset()
    useCompany().company.value = { id: 'c1', name: 'Acme', role: 'owner' }
    useState('auth-user').value = { id: 3, email: 'bia@acme.com', name: 'Bia', joined_at: '' }
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('requires a title and a person or corporation, and a valid value', async () => {
    const posts = mockApi()
    await mountModal()

    await type('0,00', 'abc')
    await submit()

    const text = document.body.textContent
    expect(text).toContain('Informe o título.')
    expect(text).toContain('Informe uma pessoa ou uma empresa.')
    expect(text).toContain('Informe um valor válido')
    expect(posts).not.toHaveBeenCalled()
  })

  it('creates a new person first, then the deal in the clicked stage', async () => {
    const posts = mockApi()
    const wrapper = await mountModal()

    await type('Ex.: Implantação CRM', ' Projeto ')
    await type('0,00', '2.500,75')
    await pick(wrapper, 0, { id: null, name: 'Carlos Mendes' })
    await pick(wrapper, 1, { id: 11, name: 'Acme SA' })
    await submit()

    expect(posts).toHaveBeenNthCalledWith(1, '/companies/c1/people', { method: 'POST', body: { name: 'Carlos Mendes' } })
    expect(posts).toHaveBeenNthCalledWith(2, '/companies/c1/deals', {
      method: 'POST',
      body: {
        name: 'Projeto',
        value: '2500.75',
        pipeline_id: 7,
        stage_id: 2,
        owner_id: 3,
        tag_ids: [],
        person_id: 42,
        corporation_id: 11
      }
    })
    expect(toastAdd).toHaveBeenCalledWith(expect.objectContaining({ title: 'Negócio criado' }))
    expect(wrapper.emitted('created')).toHaveLength(1)
    expect(wrapper.emitted('update:open')).toEqual([[false]])
  })

  it('shows the API error and stays open when saving fails', async () => {
    mockApi(vi.fn().mockRejectedValue(Object.assign(new Error('422'), {
      name: 'FetchError', status: 422, data: { detail: 'Stage does not belong to the pipeline.' }
    })))
    const wrapper = await mountModal()

    await type('Ex.: Implantação CRM', 'Projeto')
    await pick(wrapper, 1, { id: 11, name: 'Acme SA' })
    await submit()

    expect(document.querySelector('[data-testid="deal-create-error"]')!.textContent).toContain('Stage does not belong to the pipeline.')
    expect(wrapper.emitted('created')).toBeUndefined()
  })
})
