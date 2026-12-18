<!-- Edits many deals at once: only the ticked fields change, on every selected deal (all or nothing). -->
<template>
  <USlideover
    v-model:open="open"
    :title="count === 1 ? 'Editar 1 negócio' : `Editar ${count} negócios`"
    description="Marque o que alterar; o resto fica como está."
  >
    <template #body>
      <div class="space-y-5">
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="bulk-error"
        />

        <div class="space-y-2">
          <UCheckbox v-model="on.value" label="Valor (R$)" data-testid="bulk-on-value" />
          <UInput
            v-if="on.value"
            v-model="state.value"
            inputmode="decimal"
            placeholder="0,00"
            aria-label="Valor"
            class="w-full"
            data-testid="bulk-value"
          />
        </div>

        <div class="space-y-2">
          <UCheckbox v-model="on.stage" label="Funil e etapa" data-testid="bulk-on-stage" />
          <div v-if="on.stage" class="grid grid-cols-2 gap-2">
            <USelect
              :model-value="state.pipeline_id"
              :items="pipelines.map(p => ({ value: p.id, label: p.name }))"
              aria-label="Funil"
              data-testid="bulk-pipeline"
              @update:model-value="pickPipeline"
            />
            <USelect v-model="state.stage_id" :items="stageItems" aria-label="Etapa" data-testid="bulk-stage" />
          </div>
        </div>

        <div v-for="contact in CONTACTS" :key="contact.key" class="space-y-2">
          <UCheckbox v-model="on[contact.key]" :label="contact.label" :data-testid="`bulk-on-${contact.key}`" />
          <template v-if="on[contact.key]">
            <ContactPicker v-model="state[contact.key]" :resource="contact.resource" :placeholder="contact.placeholder" />
            <p class="text-xs text-muted">
              Deixe vazio para remover.
            </p>
          </template>
        </div>

        <div class="space-y-2">
          <UCheckbox v-model="on.owner" label="Responsável" data-testid="bulk-on-owner" />
          <MemberSelect v-if="on.owner" v-model="state.owner_id" />
        </div>

        <div class="space-y-2">
          <UCheckbox v-model="on.tags" label="Etiquetas" data-testid="bulk-on-tags" />
          <template v-if="on.tags">
            <URadioGroup
              v-model="state.tag_mode"
              :items="TAG_MODES"
              orientation="horizontal"
              size="sm"
              data-testid="bulk-tag-mode"
            />
            <TagSelect v-model="state.tag_ids" entity="deal" />
          </template>
        </div>

        <div class="space-y-2">
          <UCheckbox v-model="on.status" label="Status" data-testid="bulk-on-status" />
          <template v-if="on.status">
            <USelect v-model="state.status" :items="STATUS_ITEMS" aria-label="Status" class="w-full" data-testid="bulk-status" />
            <template v-if="state.status === 'lost'">
              <USelectMenu
                v-model="state.lost_reason"
                :items="reasons"
                placeholder="Motivo da perda"
                class="w-full"
                data-testid="bulk-lost-reason"
              />
              <UInput
                v-if="isOtherLostReason(state.lost_reason)"
                v-model="state.lost_reason_detail"
                :maxlength="255"
                placeholder="Qual o motivo?"
                aria-label="Qual o motivo?"
                class="w-full"
                data-testid="bulk-lost-detail"
              />
              <UTextarea
                v-model="state.lost_note"
                :rows="2"
                autoresize
                placeholder="Observação"
                class="w-full"
                data-testid="bulk-lost-note"
              />
            </template>
          </template>
        </div>

        <BulkCustomFields v-model="custom" entity="deal" />
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          label="Aplicar"
          :loading="saving"
          :disabled="saving || (!Object.values(on).some(Boolean) && !Object.keys(custom).length) || missingDetail"
          data-testid="bulk-apply"
          @click="apply"
        />
      </div>
    </template>
  </USlideover>
</template>

<script setup lang="ts">
import type { ContactPick } from './ContactPicker.vue'
import type { EditPipeline } from './PipelineEditor.vue'

const CONTACTS = [
  { key: 'person', resource: 'people', label: 'Pessoa', placeholder: 'Buscar ou criar pessoa' },
  { key: 'corporation', resource: 'corporations', label: 'Empresa', placeholder: 'Buscar ou criar empresa' }
] as const
const TAG_MODES = [
  { value: 'add', label: 'Adicionar' },
  { value: 'remove', label: 'Remover' },
  { value: 'replace', label: 'Substituir por' }
]

const props = defineProps<{ count: number, selection: object, pipelines: EditPipeline[] }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

function blank() {
  const pipeline = props.pipelines[0]
  return {
    value: '',
    pipeline_id: pipeline?.id,
    stage_id: pipeline?.stages[0]?.id,
    person: undefined as ContactPick | undefined,
    corporation: undefined as ContactPick | undefined,
    owner_id: null as number | null,
    tag_mode: 'add',
    tag_ids: [] as number[],
    status: 'open',
    lost_reason: undefined as string | undefined,
    lost_reason_detail: '',
    lost_note: ''
  }
}

const OFF = { value: false, stage: false, person: false, corporation: false, owner: false, tags: false, status: false }
const on = reactive({ ...OFF })
const state = reactive(blank())
// "Outro" needs its typed detail before applying.
const missingDetail = computed(() => on.status && state.status === 'lost' && isOtherLostReason(state.lost_reason) && !state.lost_reason_detail.trim())
const reasons = ref<string[]>([])
const custom = ref<Record<string, unknown>>({})
const saving = ref(false)
const errorMessage = ref('')

const stageItems = computed(() =>
  (props.pipelines.find(p => p.id === state.pipeline_id)?.stages ?? []).map(s => ({ value: s.id, label: s.name })))

function pickPipeline(id: number) {
  state.pipeline_id = id
  state.stage_id = props.pipelines.find(p => p.id === id)?.stages[0]?.id
}

// Every open starts with nothing ticked.
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(on, OFF)
  Object.assign(state, blank())
  custom.value = {}
  errorMessage.value = ''
})

// The company's reasons, once lost is picked; a typed reason works without them.
watch(() => on.status && state.status === 'lost', async (lost) => {
  if (!lost || reasons.value.length || !company.value) return
  try {
    const list = await api.request<{ id: number, name: string }[]>(`/companies/${company.value.id}/lost-reasons`)
    reasons.value = list.map(r => r.name)
  } catch {
    reasons.value = []
  }
})

/** The pick's id, creating it first when it's new; kept on the pick so a retry doesn't repeat it. */
async function contactId(contact: ContactPick | undefined, resource: 'people' | 'corporations') {
  if (!contact) return null
  if (contact.id === null) {
    const created = await api.request<ContactPick>(`/companies/${company.value!.id}/${resource}`, { method: 'POST', body: { name: contact.name } })
    contact.id = created.id
  }
  return contact.id
}

function problem(): string | null {
  if (on.value && parseMoney(state.value) === null) return 'Informe um valor válido, ex.: 2.500,75.'
  if (on.stage && !state.stage_id) return 'Escolha a etapa.'
  if (on.tags && state.tag_mode !== 'replace' && !state.tag_ids.length) return 'Escolha ao menos uma etiqueta.'
  return null
}

async function apply() {
  errorMessage.value = problem() ?? ''
  if (errorMessage.value || !company.value) return
  saving.value = true
  try {
    const changes: Record<string, unknown> = {}
    if (on.value) changes.value = parseMoney(state.value)
    if (on.stage) Object.assign(changes, { pipeline_id: state.pipeline_id, stage_id: state.stage_id })
    if (on.person) changes.person_id = await contactId(state.person, 'people')
    if (on.corporation) changes.corporation_id = await contactId(state.corporation, 'corporations')
    if (on.owner) changes.owner_id = state.owner_id
    if (on.tags) changes.tags = { mode: state.tag_mode, ids: state.tag_ids }
    if (on.status) {
      changes.status = state.status
      if (state.status === 'lost') Object.assign(changes, { lost_reason: state.lost_reason?.trim() ?? '', lost_note: state.lost_note.trim() })
      if (state.status === 'lost' && isOtherLostReason(state.lost_reason)) changes.lost_reason_detail = state.lost_reason_detail.trim()
    }
    if (Object.keys(custom.value).length) changes.custom_fields = { ...custom.value }
    const { count } = await api.request<{ count: number }>(`/companies/${company.value.id}/deals/bulk-update`, {
      method: 'POST',
      body: { selection: props.selection, changes }
    })
    open.value = false
    toast.add({ title: count === 1 ? '1 negócio atualizado' : `${count} negócios atualizados`, color: 'success' })
    emit('saved')
  } catch (error) {
    errorMessage.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>
