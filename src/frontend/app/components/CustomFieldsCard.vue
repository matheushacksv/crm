<!-- Custom field values of a record (person, corporation, deal): filled ones by default, inline or all-at-once editing. -->
<template>
  <UCard>
    <template #header>
      <div class="flex items-center justify-between gap-2">
        <h3 class="text-sm font-semibold text-highlighted">
          {{ title }}
        </h3>
        <div class="flex items-center gap-1">
          <UButton
            icon="i-lucide-list-filter"
            color="neutral"
            :variant="showEmpty ? 'soft' : 'ghost'"
            size="xs"
            :aria-pressed="showEmpty"
            :title="showEmpty ? 'Esconder campos vazios' : 'Mostrar campos vazios'"
            :aria-label="showEmpty ? 'Esconder campos vazios' : 'Mostrar campos vazios'"
            data-testid="fields-toggle-empty"
            @click="showEmpty = !showEmpty"
            />
          <UButton
            v-if="!editingAll"
            icon="i-lucide-pencil"
            color="neutral"
            variant="ghost"
            size="xs"
            aria-label="Editar campos"
            data-testid="fields-edit-all"
            @click="startEditAll"
          />
        </div>
      </div>
    </template>

    <div class="space-y-4">
      <UAlert v-if="error" color="error" variant="subtle" icon="i-lucide-circle-alert" :description="error" />

      <p v-if="!sections.length" class="text-sm text-muted" data-testid="fields-empty">
        Nenhum campo preenchido.
      </p>

      <component
        :is="section.group ? CollapsibleSection : 'div'"
        v-for="section in sections"
        :key="section.group?.id ?? 'ungrouped'"
        v-bind="section.group ? { title: section.group.name, count: `${section.filled}/${section.total}`, 'data-testid': 'fields-group' } : {}"
      >
        <dl class="space-y-3">
          <div v-for="field in section.fields" :key="field.key" class="group" data-testid="field-row">
            <dt class="text-xs text-muted">
              {{ field.name }}
            </dt>
            <dd v-if="editingAll" class="mt-1">
              <CustomFieldInput v-model="draft[field.key]" :field="field" />
            </dd>
            <dd v-else-if="editingKey === field.key" class="mt-1 flex items-start gap-1">
              <div class="min-w-0 flex-1">
                <CustomFieldInput v-model="oneDraft" :field="field" />
              </div>
              <UButton icon="i-lucide-check" size="xs" :loading="saving" aria-label="Salvar" data-testid="field-save-one" @click="saveOne(field)" />
              <UButton icon="i-lucide-x" size="xs" color="neutral" variant="ghost" aria-label="Cancelar" data-testid="field-cancel-one" @click="editingKey = null" />
            </dd>
            <dd v-else class="flex items-start justify-between gap-1 text-sm text-highlighted">
              <span class="min-w-0 whitespace-pre-line break-words">{{ display(field) }}</span>
              <UButton
                icon="i-lucide-pencil"
                color="neutral"
                variant="ghost"
                size="xs"
                class="shrink-0 opacity-0 focus:opacity-100 group-hover:opacity-100"
                :aria-label="`Editar ${field.name}`"
                data-testid="field-edit-one"
                @click="startEditOne(field)"
              />
            </dd>
          </div>
        </dl>
      </component>

      <div v-if="editingAll" class="flex justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" data-testid="fields-cancel" @click="editingAll = false" />
        <UButton label="Salvar" :loading="saving" data-testid="fields-save" @click="saveAll" />
      </div>
    </div>
  </UCard>
</template>

<script setup lang="ts">
import CollapsibleSection from './CollapsibleSection.vue'
import type { CustomField, FieldGroup } from '~/utils/customFields'

const props = withDefaults(defineProps<{
  title?: string
  fields: CustomField[]
  groups: FieldGroup[]
  values: Record<string, unknown>
  /** URL of the record, PATCHed with `{custom_fields}`. */
  endpoint: string
}>(), { title: 'Detalhes' })
const emit = defineEmits<{ saved: [] }>()

const api = useApi()
const { company } = useCompany()

const showEmpty = ref(false)
const editingAll = ref(false)
const editingKey = ref<string | null>(null)
const draft = ref<Record<string, unknown>>({})
const oneDraft = ref<unknown>(null)
const saving = ref(false)
const error = ref('')

const members = ref<Record<number, string>>({})
onMounted(async () => {
  if (!company.value || !props.fields.some(f => f.field_type === 'user')) return
  try {
    const page = await api.request<Page<{ user_id: number, email: string, name: string | null }>>(
      `/companies/${company.value.id}/members`, { query: { page_size: 100 } }
    )
    members.value = Object.fromEntries(page.results.map(m => [m.user_id, m.name || m.email]))
  }
  catch {
    members.value = {} // user fields show "—"
  }
})

const display = (field: CustomField) => formatFieldValue(field, props.values[field.key], id => members.value[id])
const filled = (field: CustomField) => !isEmptyValue(props.values[field.key])

// Ungrouped fields first, then the groups, each with what is visible (everything while editing all).
const sections = computed(() => {
  const byPosition = [...props.fields].sort((a, b) => a.position - b.position)
  const blocks = [
    { group: null as FieldGroup | null, all: byPosition.filter(f => f.group_id === null) },
    ...[...props.groups].sort((a, b) => a.position - b.position)
      .map(group => ({ group, all: byPosition.filter(f => f.group_id === group.id) }))
  ]
  return blocks
    .map(({ group, all }) => ({
      group,
      fields: all.filter(f => editingAll.value || showEmpty.value || filled(f) || editingKey.value === f.key),
      filled: all.filter(filled).length,
      total: all.length
    }))
    .filter(s => s.fields.length)
})

const emptyToNull = (value: unknown) => (isEmptyValue(value) ? null : value)

function startEditAll() {
  editingKey.value = null
  error.value = ''
  draft.value = Object.fromEntries(props.fields.map(f => [f.key, emptyToNull(props.values[f.key])]))
  editingAll.value = true
}

function startEditOne(field: CustomField) {
  error.value = ''
  oneDraft.value = emptyToNull(props.values[field.key])
  editingKey.value = field.key
}

async function save(changes: Record<string, unknown>) {
  saving.value = true
  error.value = ''
  try {
    await api.request(props.endpoint, { method: 'PATCH', body: { custom_fields: changes } })
    editingAll.value = false
    editingKey.value = null
    emit('saved')
  }
  catch (e) {
    error.value = apiErrorMessage(e)
  }
  finally {
    saving.value = false
  }
}

const saveOne = (field: CustomField) => save({ [field.key]: emptyToNull(oneDraft.value) })

function saveAll() {
  const changes: Record<string, unknown> = {}
  for (const { key } of props.fields) {
    const next = emptyToNull(draft.value[key])
    if (JSON.stringify(next) !== JSON.stringify(emptyToNull(props.values[key]))) changes[key] = next
  }
  if (Object.keys(changes).length) return save(changes)
  editingAll.value = false
}
</script>
