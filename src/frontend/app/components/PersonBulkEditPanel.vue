<!-- Edits many people at once: only the ticked fields change, on every selected person (all or nothing). -->
<template>
  <USlideover
    v-model:open="open"
    :title="count === 1 ? 'Editar 1 pessoa' : `Editar ${count} pessoas`"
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
          <UCheckbox v-model="on.corporation" label="Empresa" data-testid="bulk-on-corporation" />
          <template v-if="on.corporation">
            <ContactPicker v-model="state.corporation" resource="corporations" placeholder="Buscar ou criar empresa" />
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
            <TagSelect v-model="state.tag_ids" entity="person" />
          </template>
        </div>

        <BulkCustomFields v-model="custom" entity="person" />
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
import type { ContactPick } from './ContactPicker.vue'

const TAG_MODES = [
  { value: 'add', label: 'Adicionar' },
  { value: 'remove', label: 'Remover' },
  { value: 'replace', label: 'Substituir por' }
]

const props = defineProps<{ count: number, selection: object }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

const blank = () => ({
  corporation: undefined as ContactPick | undefined,
  owner_id: null as number | null,
  tag_mode: 'add',
  tag_ids: [] as number[]
})

const OFF = { corporation: false, owner: false, tags: false }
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

/** The corporation's id, creating it first when it's new; kept on the pick so a retry doesn't repeat it. */
async function corporationId() {
  const pick = state.corporation
  if (!pick) return null
  if (pick.id === null) {
    const created = await api.request<ContactPick>(`/companies/${company.value!.id}/corporations`, { method: 'POST', body: { name: pick.name } })
    pick.id = created.id
  }
  return pick.id
}

async function apply() {
  errorMessage.value = on.tags && state.tag_mode !== 'replace' && !state.tag_ids.length ? 'Escolha ao menos uma etiqueta.' : ''
  if (errorMessage.value || !company.value) return
  saving.value = true
  try {
    const changes: Record<string, unknown> = {}
    if (on.corporation) changes.corporation_id = await corporationId()
    if (on.owner) changes.owner_id = state.owner_id
    if (on.tags) changes.tags = { mode: state.tag_mode, ids: state.tag_ids }
    if (Object.keys(custom.value).length) changes.custom_fields = { ...custom.value }
    const { count } = await api.request<{ count: number }>(`/companies/${company.value.id}/people/bulk-update`, {
      method: 'POST',
      body: { selection: props.selection, changes }
    })
    open.value = false
    toast.add({ title: count === 1 ? '1 pessoa atualizada' : `${count} pessoas atualizadas`, color: 'success' })
    emit('saved')
  } catch (error) {
    errorMessage.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>
