<template>
  <div class="space-y-6">
    <UTabs v-model="entity" :items="FIELD_ENTITIES" :content="false" size="sm" class="w-fit" />

    <section class="space-y-2">
      <h2 class="font-semibold text-highlighted">Campos padrão</h2>
      <UTable :data="STANDARD_FIELDS[entity]" :columns="standardColumns" data-testid="standard-table" />
    </section>

    <section class="space-y-2">
      <div class="flex items-center justify-between gap-2">
        <h2 class="font-semibold text-highlighted">Campos personalizados</h2>
        <div v-if="canManage" class="flex gap-2">
          <UButton label="Novo grupo" icon="i-lucide-folder-plus" color="neutral" variant="outline" size="sm" data-testid="group-new" @click="openGroup(null)" />
          <UButton label="Novo campo" icon="i-lucide-plus" size="sm" data-testid="field-new" @click="openModal(null)" />
        </div>
      </div>
      <UAlert
        v-if="error"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :description="apiErrorMessage(error)"
      />
      <template v-else>
        <UTable
          v-if="ungrouped.length || !groups.length"
          :data="ungrouped"
          :columns="columnsFor(ungrouped)"
          :loading="status === 'pending'"
          empty="Nenhum campo personalizado ainda."
          data-testid="fields-table"
        />
        <div v-for="(group, index) in groups" :key="group.id" class="rounded-lg border border-default" data-testid="group">
          <div class="flex items-center justify-between gap-2 border-b border-default px-4 py-2">
            <h3 class="font-medium text-highlighted">
              {{ group.name }} <span class="text-sm text-muted">({{ fieldsOf(group).length }})</span>
            </h3>
            <div v-if="canManage" class="flex gap-1">
              <UButton icon="i-lucide-arrow-up" color="neutral" variant="ghost" size="sm" :aria-label="`Subir grupo ${group.name}`" :disabled="busy || index === 0" data-testid="group-up" @click="moveGroup(index, -1)" />
              <UButton icon="i-lucide-arrow-down" color="neutral" variant="ghost" size="sm" :aria-label="`Descer grupo ${group.name}`" :disabled="busy || index === groups.length - 1" data-testid="group-down" @click="moveGroup(index, 1)" />
              <UButton icon="i-lucide-pencil" color="neutral" variant="ghost" size="sm" :aria-label="`Renomear grupo ${group.name}`" data-testid="group-rename" @click="openGroup(group)" />
              <UButton
                icon="i-lucide-trash-2"
                :label="confirmGroupDelete === group.id ? 'Confirmar exclusão' : undefined"
                color="error"
                :variant="confirmGroupDelete === group.id ? 'solid' : 'ghost'"
                size="sm"
                :aria-label="`Excluir grupo ${group.name}`"
                :disabled="busy"
                data-testid="group-delete"
                @click="removeGroup(group)"
              />
            </div>
          </div>
          <UTable :data="fieldsOf(group)" :columns="columnsFor(fieldsOf(group))" empty="Nenhum campo neste grupo." data-testid="group-table" />
        </div>
        <p v-if="canManage && groups.length" class="text-sm text-muted">
          Ao excluir um grupo, os campos dele ficam sem grupo.
        </p>
      </template>
    </section>

    <CustomFieldModal
      v-if="company"
      v-model:open="modal.open"
      :entity="entity"
      :field="modal.field"
      :pipelines="pipelines"
      :groups="groups"
      @saved="refresh"
    />
    <FieldGroupModal v-if="company" v-model:open="groupModal.open" :entity="entity" :group="groupModal.group" @saved="refresh" />
    <StandardFieldModal
      v-model:open="standardModal.open"
      :field="standardModal.field"
      :rule="ruleOf(standardModal.field)"
      :pipelines="pipelines"
      @saved="refreshRules"
    />
  </div>
</template>

<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import { UButton, UIcon } from '#components'

defineOptions({ name: 'SettingsFieldsPage' })
useHead({ title: 'Campos personalizados | Configurações | CRM' })

const api = useApi()
const toast = useToast()
const { company } = useCompany()
const canManage = computed(() => company.value?.role === 'owner' || company.value?.role === 'admin')

const entity = ref<FieldEntity>('deal')

const { data: catalog, status, error, refresh } = await useAsyncData(
  'settings-fields',
  async () => {
    if (!company.value) return { fields: [], groups: [] }
    const base = `/companies/${company.value.id}`
    const query = { entity: entity.value, page_size: 100 }
    const [fields, groups] = await Promise.all([
      api.request<Page<CustomField>>(`${base}/custom-fields`, { query }),
      api.request<Page<FieldGroup>>(`${base}/custom-field-groups`, { query })
    ])
    return { fields: fields.results, groups: groups.results }
  },
  { watch: [company, entity] }
)
const fields = computed(() => catalog.value?.fields ?? [])
const groups = computed(() => catalog.value?.groups ?? [])
const ungrouped = computed(() => fields.value.filter(f => f.group_id === null))
const fieldsOf = (group: FieldGroup) => fields.value.filter(f => f.group_id === group.id)

const groupModal = reactive<{ open: boolean, group: FieldGroup | null }>({ open: false, group: null })
function openGroup(group: FieldGroup | null) {
  groupModal.group = group
  groupModal.open = true
}

const { data: dealRules, refresh: refreshRules } = await useAsyncData(
  'settings-deal-rules',
  async () => {
    if (!company.value || entity.value !== 'deal') return null
    const base = `/companies/${company.value.id}`
    const [pipelines, standard] = await Promise.all([
      api.request<Page<RulePipeline>>(`${base}/pipelines`, { query: { page_size: 100 } }),
      api.request<StandardRule[]>(`${base}/custom-fields/standard`)
    ])
    return { pipelines: pipelines.results, standard }
  },
  { watch: [company, entity] }
)
const pipelines = computed(() => dealRules.value?.pipelines ?? [])
const ruleOf = (field: StandardField | null) => dealRules.value?.standard.find(r => r.key === field?.key)

const standardModal = reactive<{ open: boolean, field: StandardField | null }>({ open: false, field: null })
function openStandard(field: StandardField) {
  standardModal.field = field
  standardModal.open = true
}

const modal = reactive<{ open: boolean, field: CustomField | null }>({ open: false, field: null })
function openModal(field: CustomField | null) {
  modal.field = field
  modal.open = true
}

const busy = ref(false)
const confirmDelete = ref<number | null>(null)

async function act(run: () => Promise<unknown>, failure: string) {
  busy.value = true
  try {
    await run()
    await refresh()
  } catch (err) {
    toast.add({ title: failure, description: apiErrorMessage(err), color: 'error' })
  } finally {
    busy.value = false
  }
}

// Fields keep one order per entity: swap the two fields' places in it.
function move(list: CustomField[], index: number, by: -1 | 1) {
  const ids = fields.value.map(f => f.id)
  const [a, b] = [ids.indexOf(list[index]!.id), ids.indexOf(list[index + by]!.id)]
  ;[ids[a], ids[b]] = [ids[b]!, ids[a]!]
  act(() => api.request(`/companies/${company.value!.id}/custom-fields/order`, {
    method: 'PUT',
    body: { entity: entity.value, field_ids: ids }
  }), 'Não foi possível reordenar')
}

function moveGroup(index: number, by: -1 | 1) {
  const ids = groups.value.map(g => g.id)
  ;[ids[index], ids[index + by]] = [ids[index + by]!, ids[index]!]
  act(() => api.request(`/companies/${company.value!.id}/custom-field-groups/order`, {
    method: 'PUT',
    body: { entity: entity.value, group_ids: ids }
  }), 'Não foi possível reordenar')
}

const confirmGroupDelete = ref<number | null>(null)
function removeGroup(group: FieldGroup) {
  if (confirmGroupDelete.value !== group.id) {
    confirmGroupDelete.value = group.id
    return
  }
  confirmGroupDelete.value = null
  act(() => api.request(`/companies/${company.value!.id}/custom-field-groups/${group.id}`, { method: 'DELETE' }), 'Não foi possível excluir o grupo')
}

function remove(field: CustomField) {
  if (confirmDelete.value !== field.id) {
    confirmDelete.value = field.id
    return
  }
  confirmDelete.value = null
  act(() => api.request(`/companies/${company.value!.id}/custom-fields/${field.id}`, { method: 'DELETE' }), 'Não foi possível excluir o campo')
}

const iconButton = (icon: string, label: string, testid: string, onClick: () => void, disabled = false) =>
  h(UButton, { icon, color: 'neutral', variant: 'ghost', size: 'sm', 'aria-label': label, 'data-testid': testid, disabled: disabled || busy.value, onClick })

const importantCell = (on: boolean | undefined) =>
  on ? h(UIcon, { name: 'i-lucide-star', class: 'size-4 text-primary', 'aria-label': 'Importante' }) : '—'
// The rule columns only exist for deals.
function dealColumns<T>(columns: TableColumn<T>[]) {
  return entity.value === 'deal' ? columns : []
}
const standardRequired = (field: StandardField) => {
  if (field.always) return 'Sempre'
  const rule = ruleOf(field)
  return rule?.is_required ? stagesLabel(rule, pipelines.value) : '—'
}

const standardColumns = computed<TableColumn<StandardField>[]>(() => [
  { accessorKey: 'name', header: 'Nome', cell: ({ row }) => h('span', { class: 'text-highlighted' }, row.original.name) },
  { accessorKey: 'type', header: 'Tipo' },
  ...dealColumns<StandardField>([
    { id: 'important', header: 'Importante', cell: ({ row }) => importantCell(ruleOf(row.original)?.is_important) },
    { id: 'required', header: 'Obrigatório em', cell: ({ row }) => standardRequired(row.original) }
  ]),
  {
    id: 'actions',
    header: '',
    meta: { class: { td: 'text-right' } },
    cell: ({ row }) => canManage.value && row.original.key
      ? iconButton('i-lucide-pencil', `Editar ${row.original.name}`, 'standard-edit', () => openStandard(row.original))
      : null
  }
])

const columnsFor = (list: CustomField[]): TableColumn<CustomField>[] => [
  { accessorKey: 'name', header: 'Nome', cell: ({ row }) => h('span', { class: 'text-highlighted' }, row.original.name) },
  { accessorKey: 'field_type', header: 'Tipo', cell: ({ row }) => fieldTypeLabel(row.original.field_type) },
  { id: 'options', header: 'Opções', cell: ({ row }) => row.original.options.map(o => o.label).join(', ') || '—' },
  ...dealColumns<CustomField>([
    { id: 'important', header: 'Importante', cell: ({ row }) => importantCell(row.original.is_important) },
    { id: 'required', header: 'Obrigatório', cell: ({ row }) => row.original.is_required ? 'Sim' : '—' },
    { id: 'stages', header: 'Aparece em', cell: ({ row }) => stagesLabel(row.original, pipelines.value) }
  ]),
  {
    id: 'actions',
    header: '',
    meta: { class: { td: 'text-right' } },
    cell: ({ row }) => canManage.value
      ? h('div', { class: 'flex justify-end gap-1' }, [
          iconButton('i-lucide-arrow-up', `Subir ${row.original.name}`, 'field-up', () => move(list, row.index, -1), row.index === 0),
          iconButton('i-lucide-arrow-down', `Descer ${row.original.name}`, 'field-down', () => move(list, row.index, 1), row.index === list.length - 1),
          iconButton('i-lucide-pencil', `Editar ${row.original.name}`, 'field-edit', () => openModal(row.original)),
          h(UButton, {
            icon: 'i-lucide-trash-2',
            label: confirmDelete.value === row.original.id ? 'Confirmar exclusão' : undefined,
            color: 'error',
            variant: confirmDelete.value === row.original.id ? 'solid' : 'ghost',
            size: 'sm',
            'aria-label': `Excluir ${row.original.name}`,
            'data-testid': 'field-delete',
            disabled: busy.value,
            onClick: () => remove(row.original)
          })
        ])
      : null
  }
]
</script>
