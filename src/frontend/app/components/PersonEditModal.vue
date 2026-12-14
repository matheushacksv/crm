<!-- Edits a person: name, CPF, corporation, owner, tags, phones and e-mails. -->
<template>
  <UModal v-model:open="open" title="Editar pessoa" :ui="{ content: 'max-w-xl' }">
    <template #body>
      <UForm
        id="person-edit-form"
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
          data-testid="person-edit-error"
        />

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Nome" name="name" required>
            <UInput v-model="state.name" class="w-full" />
          </UFormField>
          <UFormField label="CPF" name="cpf">
            <UInput v-model="state.cpf" placeholder="000.000.000-00" inputmode="numeric" class="w-full" />
          </UFormField>
        </div>

        <UFormField label="Empresa" name="corporation">
          <div class="flex gap-1">
            <ContactPicker v-model="state.corporation" resource="corporations" placeholder="Buscar ou criar empresa" />
            <UButton
              v-if="state.corporation"
              icon="i-lucide-x"
              color="neutral"
              variant="ghost"
              aria-label="Remover empresa"
              @click="state.corporation = undefined"
            />
          </div>
        </UFormField>

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Responsável" name="owner_id">
            <USelect v-model="state.owner_id" :items="ownerItems" class="w-full" />
          </UFormField>
          <UFormField label="Etiquetas" name="tag_ids">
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
            </USelectMenu>
          </UFormField>
        </div>

        <UFormField v-for="list in LISTS" :key="list.key" :label="list.label" :name="list.key">
          <div class="space-y-1.5">
            <div v-for="(row, i) in state[list.key]" :key="i" class="flex items-start gap-1">
              <UFormField :name="`${list.key}.${i}`" class="flex-1">
                <UInput
                  v-model="row.value"
                  :icon="list.icon"
                  :type="list.key === 'emails' ? 'email' : 'text'"
                  :inputmode="list.key === 'phones' ? 'tel' : undefined"
                  :aria-label="list.item"
                  class="w-full"
                />
              </UFormField>
              <USelect v-model="row.type" :items="list.types" :aria-label="`Tipo do ${list.item.toLowerCase()}`" class="w-48" />
              <UTooltip :text="row.is_primary ? 'Principal' : 'Tornar principal'">
                <UButton
                  :icon="row.is_primary ? 'i-lucide-star' : 'i-lucide-star-off'"
                  :color="row.is_primary ? 'warning' : 'neutral'"
                  variant="ghost"
                  :aria-label="row.is_primary ? 'Principal' : 'Tornar principal'"
                  :aria-pressed="row.is_primary"
                  data-testid="make-primary"
                  @click="makePrimary(state[list.key], i)"
                />
              </UTooltip>
              <UButton
                icon="i-lucide-trash-2"
                color="neutral"
                variant="ghost"
                :aria-label="`Remover ${list.item.toLowerCase()}`"
                @click="state[list.key].splice(i, 1)"
              />
            </div>
            <UButton
              :label="list.item"
              icon="i-lucide-plus"
              color="neutral"
              variant="link"
              size="xs"
              class="px-0 disabled:opacity-40"
              :data-testid="`add-${list.key}`"
              :disabled="state[list.key].some(row => !row.value.trim())"
              @click="state[list.key].push({ value: '', type: list.types[0]!.value, is_primary: !state[list.key].length })"
            />
          </div>
        </UFormField>
      </UForm>

      <TagCreateModal v-model:open="tagModalOpen" entity="person" :name="tagModalName" @created="onTagCreated" />
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="person-edit-form"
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
import type { ContactPick, Email, Phone } from './ContactPicker.vue'
import type { Tag } from './TagCreateModal.vue'

export interface EditablePerson {
  id: number
  name: string
  cpf: string
  owner_id: number | null
  corporation_id: number | null
  corporation_name: string | null
  tags: { id: number }[]
  phones: Phone[]
  emails: Email[]
}

interface Member {
  user_id: number
  email: string
  name: string | null
}

/** A phone or e-mail being edited: `value` is the number or the address. */
interface Row {
  value: string
  type: string
  is_primary: boolean
}

const props = defineProps<{ person: EditablePerson }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

// USelect can't hold null as an item value: "no owner" is 0 and is sent as null.
const NONE = 0
const typeItems = (labels: Record<string, string>) => Object.entries(labels).map(([value, label]) => ({ value, label }))
const LISTS = [
  { key: 'phones', label: 'Telefones', item: 'Telefone', icon: 'i-lucide-phone', types: typeItems(PHONE_TYPE_LABELS) },
  { key: 'emails', label: 'E-mails', item: 'E-mail', icon: 'i-lucide-mail', types: typeItems(EMAIL_TYPE_LABELS) }
] as const

const api = useApi()
const toast = useToast()
const { company } = useCompany()

function stateFrom(person: EditablePerson) {
  return {
    name: person.name,
    cpf: person.cpf ? formatCpf(person.cpf) : '',
    owner_id: person.owner_id ?? NONE,
    corporation: person.corporation_id
      ? { id: person.corporation_id, name: person.corporation_name ?? '', phones: [], emails: [] } as ContactPick
      : undefined,
    tag_ids: person.tags.map(t => t.id),
    phones: person.phones.map(p => ({ value: formatPhone(p.number), type: p.type, is_primary: p.is_primary })) as Row[],
    emails: person.emails.map(e => ({ value: e.email, type: e.type, is_primary: e.is_primary })) as Row[]
  }
}

const state = reactive(stateFrom(props.person))
const saving = ref(false)
const errorMessage = ref('')
const members = ref<Member[]>([])
const tags = ref<Tag[]>([])
const tagsOpen = ref(false)
const tagModalOpen = ref(false)
const tagModalName = ref('')

const ownerItems = computed(() => [
  { value: NONE, label: 'Sem responsável' },
  ...members.value.map(m => ({ label: m.name || m.email, value: m.user_id }))
])
const tagItems = computed(() => tags.value.map(t => ({ label: t.name, value: t.id, color: t.color })))

// Every open starts from the saved person and reloads the options.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  Object.assign(state, stateFrom(props.person))
  errorMessage.value = ''
  const base = `/companies/${company.value.id}`
  try {
    const [m, t] = await Promise.all([
      api.request<Page<Member>>(`${base}/members`, { query: { page_size: 100 } }),
      api.request<Page<Tag>>(`${base}/tags`, { query: { page_size: 100, entity: 'person' } })
    ])
    members.value = m.results
    tags.value = t.results
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
}, { immediate: true })

function makePrimary(rows: Row[], index: number) {
  rows.forEach((row, i) => (row.is_primary = i === index))
}

/** Opens the tag modal with the name typed in the menu; a name that already exists is just selected. */
function openTagModal(name: string) {
  tagsOpen.value = false
  const existing = tags.value.find(t => t.name.toLowerCase() === name.trim().toLowerCase())
  if (existing) return onTagCreated(existing)
  tagModalName.value = name
  tagModalOpen.value = true
}

function onTagCreated(tag: Tag) {
  if (!tags.value.some(t => t.id === tag.id)) tags.value = [...tags.value, tag]
  if (!state.tag_ids.includes(tag.id)) state.tag_ids = [...state.tag_ids, tag.id]
}

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  if (!values.name?.trim()) errors.push({ name: 'name', message: 'Informe o nome.' })
  values.phones?.forEach((row, i) => {
    if (row.value.trim() && !isValidPhone(row.value)) {
      errors.push({ name: `phones.${i}`, message: 'Telefone inválido, ex.: (11) 98765-4321.' })
    }
  })
  values.emails?.forEach((row, i) => {
    if (row.value.trim() && !isValidEmail(row.value)) {
      errors.push({ name: `emails.${i}`, message: 'E-mail inválido, ex.: nome@empresa.com.br.' })
    }
  })
  return errors
}

/** Blank rows are dropped; with no primary left, the backend makes the first one primary. */
function rows<K extends string>(list: Row[], key: K) {
  return list
    .filter(row => row.value.trim())
    .map(row => ({ [key]: row.value.trim(), type: row.type, is_primary: row.is_primary }) as Record<K, string> & Omit<Row, 'value'>)
}

/** The picked corporation's id, creating it first when it's new; kept on the pick so a retry doesn't repeat it. */
async function corporationId(): Promise<number | null> {
  const pick = state.corporation
  if (!pick) return null
  if (pick.id === null) {
    const created = await api.request<ContactPick>(`/companies/${company.value!.id}/corporations`, {
      method: 'POST',
      body: { name: pick.name }
    })
    pick.id = created.id
  }
  return pick.id
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    await api.request(`/companies/${company.value.id}/people/${props.person.id}`, {
      method: 'PATCH',
      body: {
        name: state.name.trim(),
        cpf: state.cpf.trim(),
        owner_id: state.owner_id || null,
        corporation_id: await corporationId(),
        tag_ids: state.tag_ids,
        phones: rows(state.phones, 'number'),
        emails: rows(state.emails, 'email')
      }
    })
    open.value = false
    toast.add({ title: 'Pessoa atualizada', color: 'success' })
    emit('saved')
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>
