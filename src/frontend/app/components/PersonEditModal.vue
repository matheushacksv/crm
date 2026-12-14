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
            <MemberSelect v-model="state.owner_id" />
          </UFormField>
          <UFormField label="Etiquetas" name="tag_ids">
            <TagSelect v-model="state.tag_ids" entity="person" />
          </UFormField>
        </div>

        <ContactRows v-model="state.phones" kind="phones" />
        <ContactRows v-model="state.emails" kind="emails" />
      </UForm>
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

const props = defineProps<{ person: EditablePerson }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

function stateFrom(person: EditablePerson) {
  return {
    name: person.name,
    cpf: person.cpf ? formatCpf(person.cpf) : '',
    owner_id: person.owner_id,
    corporation: person.corporation_id
      ? { id: person.corporation_id, name: person.corporation_name ?? '', phones: [], emails: [] } as ContactPick
      : undefined,
    tag_ids: person.tags.map(t => t.id),
    ...toContactRows(person)
  }
}

const state = reactive(stateFrom(props.person))
const saving = ref(false)
const errorMessage = ref('')

// Every open starts from the saved person.
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(state, stateFrom(props.person))
  errorMessage.value = ''
})

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = contactRowErrors(values)
  if (!values.name?.trim()) errors.unshift({ name: 'name', message: 'Informe o nome.' })
  return errors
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
        owner_id: state.owner_id,
        corporation_id: await corporationId(),
        tag_ids: state.tag_ids,
        ...fromContactRows(state)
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
