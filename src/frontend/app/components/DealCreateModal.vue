<template>
  <UModal v-model:open="open" title="Novo negócio" :ui="{ content: 'max-w-lg' }">
    <template #body>
      <UForm
        id="deal-create-form"
        ref="form"
        :state="state"
        :validate="validate"
        class="space-y-4"
        @submit="onSubmit"
        @keydown.enter="preventEnterSubmit"
      >
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="deal-create-error"
        />

        <div>
          <UFormField label="Título" name="name" required>
            <UInput v-model="state.name" placeholder="Ex.: Implantação CRM" autofocus class="w-full" />
          </UFormField>
          <UButton
            v-if="!showTags"
            label="Etiqueta"
            icon="i-lucide-plus"
            color="neutral"
            variant="link"
            size="xs"
            class="mt-1 px-0"
            data-testid="show-tags"
            @click="showTags = true; tagsOpen = true"
          />
        </div>

        <UFormField v-if="showTags" label="Etiquetas" name="tag_ids">
          <USelectMenu
            v-model="state.tag_ids"
            v-model:open="tagsOpen"
            :items="tagItems"
            value-key="value"
            multiple
            :create-item="{ when: 'always', position: 'bottom' }"
            placeholder="Selecione ou crie"
            class="w-full"
            @create="openTagModal"
          >
            <template #item-leading="{ item }">
              <span class="size-2.5 shrink-0 rounded-full" :style="{ backgroundColor: item.color }" />
            </template>
            <template #content-bottom>
              <div class="border-t border-default p-1">
                <UButton
                  label="Nova etiqueta"
                  icon="i-lucide-plus"
                  color="neutral"
                  variant="ghost"
                  size="sm"
                  block
                  class="justify-start"
                  data-testid="new-tag"
                  @click="openTagModal('')"
                />
              </div>
            </template>
          </USelectMenu>
        </UFormField>

        <UFormField label="Pessoa" name="person" description="Pessoa e/ou empresa: informe ao menos uma.">
          <ContactPicker
            v-model="state.person"
            resource="people"
            placeholder="Buscar ou criar pessoa"
            @update:model-value="mirrorTitle = false"
          />
          <ContactDetails
            v-model:phones="state.personExtra.phones"
            v-model:emails="state.personExtra.emails"
            name="personExtra"
            :contact="state.person"
          />
        </UFormField>

        <UFormField label="Empresa" name="corporation">
          <ContactPicker v-model="state.corporation" resource="corporations" placeholder="Buscar ou criar empresa" />
          <ContactDetails
            v-model:phones="state.corporationExtra.phones"
            v-model:emails="state.corporationExtra.emails"
            name="corporationExtra"
            :contact="state.corporation"
          />
        </UFormField>

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Funil" name="pipeline_id" required>
            <USelect
              v-model="state.pipeline_id"
              :items="pipelineItems"
              class="w-full"
              @update:model-value="onPipelineChange"
            />
          </UFormField>

          <UFormField label="Etapa" name="stage_id" required>
            <USelect v-model="state.stage_id" :items="stageItems" class="w-full" />
          </UFormField>
        </div>

        <UFormField label="Proprietário" name="owner_id">
          <USelect v-model="state.owner_id" :items="ownerItems" class="w-full" />
        </UFormField>

        <UFormField label="Valor (R$)" name="value">
          <UInput
            v-model="state.value"
            inputmode="decimal"
            placeholder="0,00"
            class="w-full"
          />
        </UFormField>
      </UForm>

      <TagCreateModal
        v-model:open="tagModalOpen"
        entity="deal"
        :name="tagModalName"
        @created="onTagCreated"
      />
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="deal-create-form"
          label="Salvar"
          :loading="saving"
          :disabled="saving"
        />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'
import type { ContactPick } from './ContactPicker.vue'
import type { Tag } from './TagCreateModal.vue'

interface Stage {
  id: number
  name: string
}

interface Pipeline {
  id: number
  name: string
  stages: Stage[]
}

interface Member {
  user_id: number
  email: string
  name: string | null
}

/** Phones/e-mails typed in the modal, to add to the picked person or corporation on save. */
interface ContactExtra {
  phones: string[]
  emails: string[]
}

const props = defineProps<{ pipelineId: number, stageId: number }>()
const emit = defineEmits<{ created: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { user } = useAuth()
const { company } = useCompany()

function blankState() {
  return {
    name: '',
    value: '',
    person: undefined as ContactPick | undefined,
    corporation: undefined as ContactPick | undefined,
    personExtra: { phones: [], emails: [] } as ContactExtra,
    corporationExtra: { phones: [], emails: [] } as ContactExtra,
    pipeline_id: props.pipelineId,
    stage_id: props.stageId,
    owner_id: user.value?.id,
    tag_ids: [] as number[]
  }
}

const state = reactive(blankState())
const saving = ref(false)
const form = useTemplateRef('form')
const errorMessage = ref('')
const showTags = ref(false)
const tagsOpen = ref(false)
const tagModalOpen = ref(false)
const tagModalName = ref('')
// The title is copied into "Pessoa" (as a new person) until the user picks a person themselves.
const mirrorTitle = ref(true)

const pipelines = ref<Pipeline[]>([])
const members = ref<Member[]>([])
const tags = ref<Tag[]>([])

const pipelineItems = computed(() => pipelines.value.map(p => ({ label: p.name, value: p.id })))
const stageItems = computed(() =>
  (pipelines.value.find(p => p.id === state.pipeline_id)?.stages ?? []).map(s => ({ label: s.name, value: s.id }))
)
const ownerItems = computed(() => members.value.map(m => ({ label: m.name || m.email, value: m.user_id })))
const tagItems = computed(() => tags.value.map(t => ({ label: t.name, value: t.id, color: t.color })))

// Every open starts clean, preset with the clicked column; options are (re)loaded too.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  Object.assign(state, blankState())
  errorMessage.value = ''
  showTags.value = false
  mirrorTitle.value = true
  const base = `/companies/${company.value.id}`
  const query = { page_size: 100 }
  try {
    const [p, m, t] = await Promise.all([
      api.request<Page<Pipeline>>(`${base}/pipelines`, { query }),
      api.request<Page<Member>>(`${base}/members`, { query }),
      api.request<Page<Tag>>(`${base}/tags`, { query: { ...query, entity: 'deal' } })
    ])
    pipelines.value = p.results
    members.value = m.results
    tags.value = t.results
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
}, { immediate: true })

watch(() => state.name, (name) => {
  if (!mirrorTitle.value) return
  const personName = name.trim()
  state.person = personName ? { id: null, name: personName, phones: [], emails: [] } : undefined
})

// Picking a person or corporation (also by "create") clears the "one of the two" error.
watch(() => [state.person, state.corporation], () => {
  form.value?.validate({ name: 'person', silent: true })
})

function onPipelineChange(pipelineId: number) {
  state.stage_id = pipelines.value.find(p => p.id === pipelineId)?.stages[0]?.id ?? state.stage_id
}

function selectTag(id: number) {
  if (!state.tag_ids.includes(id)) state.tag_ids = [...state.tag_ids, id]
}

/** Opens the tag modal with the name typed in the menu; a name that already exists is just selected. */
function openTagModal(name: string) {
  tagsOpen.value = false
  const existing = tags.value.find(t => t.name.toLowerCase() === name.trim().toLowerCase())
  if (existing) return selectTag(existing.id)
  tagModalName.value = name
  tagModalOpen.value = true
}

function onTagCreated(tag: Tag) {
  tags.value = [...tags.value, tag]
  selectTag(tag.id)
}

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  if (!values.name?.trim()) errors.push({ name: 'name', message: 'Informe o título.' })
  if (parseMoney(values.value ?? '') === null) {
    errors.push({ name: 'value', message: 'Informe um valor válido, ex.: 2.500,75.' })
  }
  // Blank inputs are skipped on save; extras of a cleared contact are hidden and unused.
  for (const key of ['person', 'corporation'] as const) {
    const extra = values[`${key}Extra`]
    if (!values[key] || !extra) continue
    extra.phones.forEach((phone, i) => {
      if (phone.trim() && !isValidPhone(phone)) {
        errors.push({ name: `${key}Extra.phones.${i}`, message: 'Telefone inválido, ex.: (11) 98765-4321.' })
      }
    })
    extra.emails.forEach((email, i) => {
      if (email.trim() && !isValidEmail(email)) {
        errors.push({ name: `${key}Extra.emails.${i}`, message: 'E-mail inválido, ex.: nome@empresa.com.br.' })
      }
    })
  }
  if (!values.person && !values.corporation) {
    errors.push({ name: 'person', message: 'Informe uma pessoa ou uma empresa.' })
  }
  return errors
}

/**
 * Returns the id of the picked person/corporation, creating it first when new.
 * Phones/e-mails typed in the modal go with the creation, or are appended to an existing record.
 * The pick is updated after each request, so a retry after a failed deal save repeats nothing.
 */
async function saveContact(
  pick: ContactPick | undefined,
  extra: ContactExtra,
  resource: 'people' | 'corporations'
): Promise<number | null> {
  if (!pick) return null
  const newPhones = extra.phones.map(n => n.trim()).filter(Boolean).map(number => ({ number }))
  const newEmails = extra.emails.map(e => e.trim()).filter(Boolean).map(email => ({ email }))
  if (pick.id !== null && !newPhones.length && !newEmails.length) return pick.id

  const url = `/companies/${company.value!.id}/${resource}`
  const body = { phones: [...pick.phones, ...newPhones], emails: [...pick.emails, ...newEmails] }
  const saved = pick.id === null
    ? await api.request<ContactPick>(url, { method: 'POST', body: { name: pick.name, ...body } })
    : await api.request<ContactPick>(`${url}/${pick.id}`, { method: 'PATCH', body })
  Object.assign(pick, { id: saved.id, phones: saved.phones, emails: saved.emails })
  Object.assign(extra, { phones: [], emails: [] })
  return saved.id
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    const body = {
      name: state.name.trim(),
      value: parseMoney(state.value),
      pipeline_id: state.pipeline_id,
      stage_id: state.stage_id,
      owner_id: state.owner_id ?? null,
      tag_ids: state.tag_ids,
      person_id: await saveContact(state.person, state.personExtra, 'people'),
      corporation_id: await saveContact(state.corporation, state.corporationExtra, 'corporations')
    }
    await api.request(`/companies/${company.value.id}/deals`, { method: 'POST', body })
    open.value = false
    toast.add({ title: 'Negócio criado', color: 'success' })
    emit('created')
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>
