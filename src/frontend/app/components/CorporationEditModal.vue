<!-- Edits a corporation: name, CNPJ, segment, site, address, owner, tags, phones and e-mails. -->
<template>
  <UModal v-model:open="open" title="Editar empresa" :ui="{ content: 'max-w-2xl' }">
    <template #body>
      <UForm
        id="corporation-edit-form"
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
          data-testid="corporation-edit-error"
        />

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Nome" name="name" required>
            <UInput v-model="state.name" class="w-full" />
          </UFormField>
          <UFormField label="CNPJ" name="cnpj">
            <UInput v-model="state.cnpj" placeholder="00.000.000/0000-00" class="w-full" />
          </UFormField>
          <UFormField label="Segmento" name="segment">
            <UInput v-model="state.segment" placeholder="Ex.: Indústria" class="w-full" />
          </UFormField>
          <UFormField label="Site" name="website">
            <UInput v-model="state.website" placeholder="empresa.com.br" class="w-full" />
          </UFormField>
          <UFormField label="Responsável" name="owner_id">
            <MemberSelect v-model="state.owner_id" />
          </UFormField>
          <UFormField label="Etiquetas" name="tag_ids">
            <TagSelect v-model="state.tag_ids" entity="corporation" />
          </UFormField>
        </div>

        <fieldset class="grid gap-4 sm:grid-cols-6">
          <legend class="mb-2 text-sm font-medium text-highlighted">
            Endereço
          </legend>
          <UFormField label="CEP" name="zip_code" class="sm:col-span-2">
            <UInput v-model="state.zip_code" placeholder="00000-000" inputmode="numeric" class="w-full" />
          </UFormField>
          <UFormField label="Rua" name="street" class="sm:col-span-4">
            <UInput v-model="state.street" class="w-full" />
          </UFormField>
          <UFormField label="Número" name="number" class="sm:col-span-2">
            <UInput v-model="state.number" class="w-full" />
          </UFormField>
          <UFormField label="Complemento" name="complement" class="sm:col-span-4">
            <UInput v-model="state.complement" class="w-full" />
          </UFormField>
          <UFormField label="Bairro" name="neighborhood" class="sm:col-span-2">
            <UInput v-model="state.neighborhood" class="w-full" />
          </UFormField>
          <UFormField label="Cidade" name="city" class="sm:col-span-3">
            <UInput v-model="state.city" class="w-full" />
          </UFormField>
          <UFormField label="UF" name="state">
            <USelect v-model="state.state" :items="STATE_ITEMS" class="w-full" />
          </UFormField>
        </fieldset>

        <ContactRows v-model="state.phones" kind="phones" />
        <ContactRows v-model="state.emails" kind="emails" />
      </UForm>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="corporation-edit-form"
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
import type { Email, Phone } from './ContactPicker.vue'

export interface EditableCorporation {
  id: number
  name: string
  cnpj: string
  website: string
  segment: string
  zip_code: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
  owner_id: number | null
  tags: { id: number }[]
  phones: Phone[]
  emails: Email[]
}

const props = defineProps<{ corporation: EditableCorporation }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

// USelect can't hold '' as an item value: "no state" is 'none' and is sent as ''.
const NO_STATE = 'none'
const STATE_ITEMS = [
  { value: NO_STATE, label: '—' },
  ...'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(' ').map(uf => ({ value: uf, label: uf }))
]
const TEXT_FIELDS = ['website', 'segment', 'street', 'number', 'complement', 'neighborhood', 'city'] as const

const api = useApi()
const toast = useToast()
const { company } = useCompany()

function stateFrom(c: EditableCorporation) {
  return {
    name: c.name,
    cnpj: c.cnpj ? formatCnpj(c.cnpj) : '',
    zip_code: c.zip_code ? formatZip(c.zip_code) : '',
    state: c.state || NO_STATE,
    ...Object.fromEntries(TEXT_FIELDS.map(field => [field, c[field]])) as Record<typeof TEXT_FIELDS[number], string>,
    owner_id: c.owner_id,
    tag_ids: c.tags.map(t => t.id),
    ...toContactRows(c)
  }
}

const state = reactive(stateFrom(props.corporation))
const saving = ref(false)
const errorMessage = ref('')

// Every open starts from the saved corporation.
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(state, stateFrom(props.corporation))
  errorMessage.value = ''
})

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = contactRowErrors(values)
  if (!values.name?.trim()) errors.unshift({ name: 'name', message: 'Informe o nome.' })
  // The backend keeps only the digits of the CEP and wants all 8.
  const zip = values.zip_code?.replace(/\D/g, '') ?? ''
  if (zip && zip.length !== 8) errors.push({ name: 'zip_code', message: 'CEP inválido, ex.: 01310-100.' })
  return errors
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    await api.request(`/companies/${company.value.id}/corporations/${props.corporation.id}`, {
      method: 'PATCH',
      body: {
        name: state.name.trim(),
        cnpj: state.cnpj.trim(),
        zip_code: state.zip_code.trim(),
        state: state.state === NO_STATE ? '' : state.state,
        ...Object.fromEntries(TEXT_FIELDS.map(field => [field, state[field].trim()])),
        owner_id: state.owner_id,
        tag_ids: state.tag_ids,
        ...fromContactRows(state)
      }
    })
    open.value = false
    toast.add({ title: 'Empresa atualizada', color: 'success' })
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
