<!-- One section of custom field values (a group, or the ungrouped ones): filled ones by default, inline or all-at-once editing. -->
<template>
  <SidebarSection
    v-model:show-empty="showEmpty"
    :title="title"
    :section-key="sectionKey"
    :fields="sorted.map(f => ({ key: f.key, label: f.name }))"
    :bare="bare"
    :count="counter ? `${filledCount}/${fields.length}` : undefined"
    :editing="editingAll"
    :can-edit="fields.length > 0"
    :saving="saving"
    :error="error"
    @edit="startEditAll"
    @cancel="editingAll = false"
    @save="saveAll"
  >
    <p v-if="!fields.length" class="text-sm text-muted" data-testid="fields-none">
      Nenhum campo personalizado.
      <NuxtLink to="/settings/fields" class="text-primary hover:underline">
        Gerenciar campos
      </NuxtLink>
    </p>
    <p v-else-if="!visible.length" class="text-sm text-muted" data-testid="fields-empty">
      Nenhum campo preenchido.
    </p>
    <dl>
      <SidebarRow
        v-for="field in visible"
        :key="field.key"
        :label="field.name"
        :editing="editingAll"
        :editing-one="editingKey === field.key"
        :saving="saving"
        :required-for="requiredKeys?.includes(field.key) ? requiredFor : undefined"
        editable
        @edit="startEditOne(field)"
        @save="saveOne(field)"
        @cancel="editingKey = null"
      >
        {{ display(field) }}
        <template #editor>
          <CustomFieldInput v-if="editingAll" v-model="draft[field.key]" :field="field" />
          <CustomFieldInput v-else v-model="oneDraft" :field="field" />
        </template>
      </SidebarRow>
    </dl>
  </SidebarSection>
</template>

<script setup lang="ts">
import type { CustomField } from '~/utils/customFields'

const props = defineProps<{
  title: string
  /** Only the fields of this section. */
  fields: CustomField[]
  values: Record<string, unknown>
  /** URL of the record, PATCHed with `{custom_fields}`. */
  endpoint: string
  /** Key of the section in the deal page layout (`details`, `group:{id}`): its order and hidden fields apply, and it gets the ⋯ menu. */
  sectionKey?: string
  /** Shows "filled/total" next to the title. */
  counter?: boolean
  /** Embedded in another section: just the rows, all of them (empty ones too). */
  bare?: boolean
  /** Keys of the fields marked as required to enter the stage named `requiredFor`. */
  requiredKeys?: string[]
  requiredFor?: string
}>()
const emit = defineEmits<{ saved: [] }>()

const api = useApi()
const { company } = useCompany()
const { layout } = useDealSidebar()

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
const filledCount = computed(() => props.fields.filter(filled).length)

// What is visible: everything while editing all or with the filter on, else the filled ones (and the one being edited).
const sorted = computed(() => [...props.fields].sort((a, b) => a.position - b.position))
const visible = computed(() => (props.sectionKey ? arrangeRows(sorted.value, layout.value, props.sectionKey) : sorted.value)
  .filter(f => editingAll.value || showEmpty.value || props.bare || filled(f) || editingKey.value === f.key))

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
