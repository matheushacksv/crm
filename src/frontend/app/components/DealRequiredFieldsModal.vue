<!-- Moving a deal into a stage that requires fields it leaves empty: asks for just those and moves it. -->
<template>
  <UModal
    v-model:open="open"
    title="Preencha os campos obrigatórios"
    description="Para mover para esta etapa, preencha:"
    :ui="{ content: 'max-w-xl' }"
  >
    <template #body>
      <div v-if="loading" class="flex justify-center py-6" data-testid="required-loading">
        <UIcon name="i-lucide-loader-circle" class="size-5 animate-spin text-muted" />
      </div>
      <UForm
        v-else
        id="deal-required-form"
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
          data-testid="required-error"
        />

        <UFormField v-if="missing.standard.includes('value')" label="Valor (R$)" name="value">
          <UInput v-model="state.value" inputmode="decimal" placeholder="0,00" class="w-full" />
        </UFormField>

        <UFormField v-for="contact in CONTACTS.filter(c => missing.standard.includes(c.key))" :key="contact.key" :label="contact.label" :name="contact.key">
          <ContactPicker v-model="state[contact.key]" :resource="contact.resource" :placeholder="contact.placeholder" />
        </UFormField>

        <UFormField v-if="missing.standard.includes('owner')" label="Responsável" name="owner_id">
          <MemberSelect v-model="state.owner_id" />
        </UFormField>
        <UFormField v-if="missing.standard.includes('tags')" label="Etiquetas" name="tag_ids">
          <TagSelect v-model="state.tag_ids" entity="deal" />
        </UFormField>

        <UFormField v-for="field in missing.custom" :key="field.id" :label="field.name" :name="`cf_${field.key}`">
          <CustomFieldInput v-model="state.custom[field.key]" :field="field" />
        </UFormField>
      </UForm>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="deal-required-form"
          label="Salvar"
          :loading="saving"
          :disabled="saving || loading"
        />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'
import type { ContactPick } from './ContactPicker.vue'
import type { CustomField, StandardRule } from '~/utils/customFields'

export interface MovedDeal extends RequiredCheckDeal {
  id: number
  stage_id: number
  pipeline_id: number
}

const CONTACTS = [
  { key: 'person', resource: 'people', label: 'Pessoa', placeholder: 'Buscar ou criar pessoa' },
  { key: 'corporation', resource: 'corporations', label: 'Empresa', placeholder: 'Buscar ou criar empresa' }
] as const

const props = defineProps<{ dealId: number, stageId: number, pipelineId?: number }>()
const emit = defineEmits<{ moved: [deal: MovedDeal] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

const loading = ref(false)
const saving = ref(false)
const errorMessage = ref('')
const missing = ref<ReturnType<typeof missingRequired>>({ standard: [], custom: [] })
const state = reactive({
  value: '',
  person: undefined as ContactPick | undefined,
  corporation: undefined as ContactPick | undefined,
  owner_id: null as number | null,
  tag_ids: [] as number[],
  custom: {} as Record<string, unknown>
})

// Every open reloads the deal and the rules, so what is asked is what is missing now.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  const base = `/companies/${company.value.id}`
  loading.value = true
  errorMessage.value = ''
  Object.assign(state, { value: '', person: undefined, corporation: undefined, owner_id: null, tag_ids: [], custom: {} })
  try {
    const [deal, fields, standard] = await Promise.all([
      api.request<MovedDeal>(`${base}/deals/${props.dealId}`),
      api.request<Page<CustomField>>(`${base}/custom-fields`, { query: { entity: 'deal', page_size: 100 } }),
      api.request<StandardRule[]>(`${base}/custom-fields/standard`)
    ])
    missing.value = missingRequired(deal, props.stageId, fields.results, standard)
  }
  catch (error) {
    missing.value = { standard: [], custom: [] }
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    loading.value = false
  }
}, { immediate: true })

const REQUIRED = 'Preencha este campo.'

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  const need = (name: string, filled: boolean) => filled || errors.push({ name, message: REQUIRED })
  const shown = missing.value.standard
  if (shown.includes('value')) {
    const parsed = parseMoney(values.value ?? '')
    if (parsed === null || Number(parsed) === 0) errors.push({ name: 'value', message: 'Informe um valor válido, ex.: 2.500,75.' })
  }
  if (shown.includes('person')) need('person', !!values.person)
  if (shown.includes('corporation')) need('corporation', !!values.corporation)
  if (shown.includes('owner')) need('owner_id', values.owner_id != null)
  if (shown.includes('tags')) need('tag_ids', !!values.tag_ids?.length)
  for (const field of missing.value.custom) need(`cf_${field.key}`, !isEmptyValue(values.custom?.[field.key]))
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
  const shown = missing.value.standard
  try {
    const body: Record<string, unknown> = { stage_id: props.stageId }
    if (props.pipelineId !== undefined) body.pipeline_id = props.pipelineId
    if (shown.includes('value')) body.value = parseMoney(state.value)
    if (shown.includes('person')) body.person_id = await contactId('person', 'people')
    if (shown.includes('corporation')) body.corporation_id = await contactId('corporation', 'corporations')
    if (shown.includes('owner')) body.owner_id = state.owner_id
    if (shown.includes('tags')) body.tag_ids = state.tag_ids
    if (missing.value.custom.length) {
      body.custom_fields = Object.fromEntries(missing.value.custom.map(f => [f.key, state.custom[f.key]]))
    }
    const deal = await api.request<MovedDeal>(`/companies/${company.value.id}/deals/${props.dealId}`, { method: 'PATCH', body })
    open.value = false
    toast.add({ title: 'Negócio movido', color: 'success' })
    emit('moved', deal)
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>
