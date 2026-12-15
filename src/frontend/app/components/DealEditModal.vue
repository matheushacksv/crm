<!-- Edits a deal: title, value, person, corporation, owner and tags. `focus="value"` opens with the value field focused. -->
<template>
  <UModal
    v-model:open="open"
    title="Editar negócio"
    :content="{ onOpenAutoFocus }"
    :ui="{ content: 'max-w-xl' }"
  >
    <template #body>
      <UForm
        id="deal-edit-form"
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
          data-testid="deal-edit-error"
        />

        <div class="grid gap-4 sm:grid-cols-[minmax(0,1fr)_10rem]">
          <UFormField label="Título" name="name" required>
            <UInput v-model="state.name" class="w-full" />
          </UFormField>
          <UFormField label="Valor (R$)" name="value">
            <UInput
              ref="valueInput"
              v-model="state.value"
              inputmode="decimal"
              placeholder="0,00"
              class="w-full"
            />
          </UFormField>
        </div>

        <UFormField v-for="contact in CONTACTS" :key="contact.key" :label="contact.label" :name="contact.key">
          <div class="flex gap-1">
            <ContactPicker v-model="state[contact.key]" :resource="contact.resource" :placeholder="contact.placeholder" />
            <UButton
              v-if="state[contact.key]"
              icon="i-lucide-x"
              color="neutral"
              variant="ghost"
              :aria-label="contact.remove"
              @click="state[contact.key] = undefined"
            />
          </div>
        </UFormField>

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Responsável" name="owner_id">
            <MemberSelect v-model="state.owner_id" />
          </UFormField>
          <UFormField label="Etiquetas" name="tag_ids">
            <TagSelect v-model="state.tag_ids" entity="deal" />
          </UFormField>
        </div>
      </UForm>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="deal-edit-form"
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

export interface EditableDeal {
  id: number
  name: string
  value: string
  person_id: number | null
  person_name: string | null
  corporation_id: number | null
  corporation_name: string | null
  owner_id: number | null
  tags: { id: number }[]
}

const CONTACTS = [
  { key: 'person', resource: 'people', label: 'Pessoa', placeholder: 'Buscar ou criar pessoa', remove: 'Remover pessoa' },
  { key: 'corporation', resource: 'corporations', label: 'Empresa', placeholder: 'Buscar ou criar empresa', remove: 'Remover empresa' }
] as const

const props = defineProps<{ deal: EditableDeal, focus?: 'value' }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()
const valueInput = useTemplateRef('valueInput')

function pick(id: number | null, name: string | null): ContactPick | undefined {
  return id ? { id, name: name ?? '', phones: [], emails: [] } : undefined
}

function stateFrom(deal: EditableDeal) {
  return {
    name: deal.name,
    value: formatMoney(deal.value).replace(/R\$\s*/, ''),
    person: pick(deal.person_id, deal.person_name),
    corporation: pick(deal.corporation_id, deal.corporation_name),
    owner_id: deal.owner_id,
    tag_ids: deal.tags.map(t => t.id)
  }
}

const state = reactive(stateFrom(props.deal))
const saving = ref(false)
const errorMessage = ref('')

// Every open starts from the saved deal.
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(state, stateFrom(props.deal))
  errorMessage.value = ''
})

function onOpenAutoFocus(event: Event) {
  if (props.focus !== 'value') return
  event.preventDefault()
  const input = valueInput.value?.inputRef
  input?.focus()
  input?.select()
}

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  if (!values.name?.trim()) errors.push({ name: 'name', message: 'Informe o título.' })
  if (parseMoney(values.value ?? '') === null) {
    errors.push({ name: 'value', message: 'Informe um valor válido, ex.: 2.500,75.' })
  }
  if (!values.person && !values.corporation) {
    errors.push({ name: 'person', message: 'Informe uma pessoa ou uma empresa.' })
  }
  return errors
}

/** The pick's id, creating the record first when it's new; kept on the pick so a retry doesn't repeat it. */
async function contactId(key: 'person' | 'corporation', resource: 'people' | 'corporations'): Promise<number | null> {
  const contact = state[key]
  if (!contact) return null
  if (contact.id === null) {
    const created = await api.request<ContactPick>(`/companies/${company.value!.id}/${resource}`, {
      method: 'POST',
      body: { name: contact.name }
    })
    contact.id = created.id
  }
  return contact.id
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    await api.request(`/companies/${company.value.id}/deals/${props.deal.id}`, {
      method: 'PATCH',
      body: {
        name: state.name.trim(),
        value: parseMoney(state.value),
        person_id: await contactId('person', 'people'),
        corporation_id: await contactId('corporation', 'corporations'),
        owner_id: state.owner_id,
        tag_ids: state.tag_ids
      }
    })
    open.value = false
    toast.add({ title: 'Negócio atualizado', color: 'success' })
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
