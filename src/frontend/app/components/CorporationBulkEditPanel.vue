<!-- Edits many corporations at once: only the ticked fields change, on every selected one (all or nothing). -->
<template>
  <USlideover
    v-model:open="open"
    :title="count === 1 ? 'Editar 1 empresa' : `Editar ${count} empresas`"
    description="Marque o que alterar; o resto fica como está. Um campo de texto vazio é limpo."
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
          <UCheckbox v-model="on.owner_id" label="Responsável" data-testid="bulk-on-owner_id" />
          <MemberSelect v-if="on.owner_id" v-model="state.owner_id" />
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
            <TagSelect v-model="state.tag_ids" entity="corporation" />
          </template>
        </div>

        <div v-for="field in TEXT_FIELDS" :key="field.key" class="space-y-2">
          <UCheckbox v-model="on[field.key]" :label="field.label" :data-testid="`bulk-on-${field.key}`" />
          <UInput
            v-if="on[field.key]"
            v-model="state[field.key]"
            :placeholder="field.placeholder"
            :aria-label="field.label"
            class="w-full"
            :data-testid="`bulk-${field.key}`"
          />
        </div>

        <div class="space-y-2">
          <UCheckbox v-model="on.state" label="UF" data-testid="bulk-on-state" />
          <USelect v-if="on.state" v-model="state.state" :items="STATES" aria-label="UF" class="w-full" data-testid="bulk-state" />
        </div>

        <BulkCustomFields v-model="custom" entity="corporation" />
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          label="Aplicar"
          :loading="saving"
          :disabled="saving || (!Object.values(on).some(Boolean) && !Object.keys(custom).length)"
          data-testid="bulk-apply"
          @click="apply"
        />
      </div>
    </template>
  </USlideover>
</template>

<script setup lang="ts">
const TAG_MODES = [
  { value: 'add', label: 'Adicionar' },
  { value: 'remove', label: 'Remover' },
  { value: 'replace', label: 'Substituir por' }
]
const TEXT_FIELDS = [
  { key: 'website', label: 'Site', placeholder: 'empresa.com.br' },
  { key: 'segment', label: 'Segmento', placeholder: 'Ex.: Indústria' },
  { key: 'zip_code', label: 'CEP', placeholder: '00000-000' },
  { key: 'street', label: 'Rua', placeholder: '' },
  { key: 'number', label: 'Número', placeholder: '' },
  { key: 'complement', label: 'Complemento', placeholder: '' },
  { key: 'neighborhood', label: 'Bairro', placeholder: '' },
  { key: 'city', label: 'Cidade', placeholder: '' }
] as const
// USelect can't hold '' as an item value: "no state" is 'none' and is sent as ''.
const NO_STATE = 'none'
const STATES = [{ value: NO_STATE, label: '—' }, ...STATE_ITEMS]

const props = defineProps<{ count: number, selection: object }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

const blank = () => ({
  owner_id: null as number | null,
  tag_mode: 'add',
  tag_ids: [] as number[],
  website: '',
  segment: '',
  zip_code: '',
  street: '',
  number: '',
  complement: '',
  neighborhood: '',
  city: '',
  state: NO_STATE
})

const OFF = Object.fromEntries(['owner_id', 'tags', 'state', ...TEXT_FIELDS.map(f => f.key)].map(k => [k, false])) as Record<
  'owner_id' | 'tags' | 'state' | (typeof TEXT_FIELDS)[number]['key'], boolean
>
const on = reactive({ ...OFF })
const state = reactive(blank())
const custom = ref<Record<string, unknown>>({})
const saving = ref(false)
const errorMessage = ref('')

// Every open starts with nothing ticked.
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(on, OFF)
  Object.assign(state, blank())
  custom.value = {}
  errorMessage.value = ''
})

async function apply() {
  errorMessage.value = on.tags && state.tag_mode !== 'replace' && !state.tag_ids.length ? 'Escolha ao menos uma etiqueta.' : ''
  if (errorMessage.value || !company.value) return
  saving.value = true
  try {
    const changes: Record<string, unknown> = {}
    if (on.owner_id) changes.owner_id = state.owner_id
    if (on.tags) changes.tags = { mode: state.tag_mode, ids: state.tag_ids }
    for (const { key } of TEXT_FIELDS) if (on[key]) changes[key] = state[key].trim()
    if (on.state) changes.state = state.state === NO_STATE ? '' : state.state
    if (Object.keys(custom.value).length) changes.custom_fields = { ...custom.value }
    const { count } = await api.request<{ count: number }>(`/companies/${company.value.id}/corporations/bulk-update`, {
      method: 'POST',
      body: { selection: props.selection, changes }
    })
    open.value = false
    toast.add({ title: count === 1 ? '1 empresa atualizada' : `${count} empresas atualizadas`, color: 'success' })
    emit('saved')
  } catch (error) {
    errorMessage.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>
