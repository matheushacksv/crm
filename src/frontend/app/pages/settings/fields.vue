<template>
  <UDashboardPanel id="settings-fields">
    <template #header>
      <UDashboardNavbar title="Campos personalizados">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template v-if="canManage" #right>
          <UButton label="Novo campo" icon="i-lucide-plus" size="sm" data-testid="field-new" @click="openModal(null)" />
        </template>
      </UDashboardNavbar>
      <UDashboardToolbar>
        <UTabs v-model="entity" :items="FIELD_ENTITIES" :content="false" size="sm" variant="link" />
      </UDashboardToolbar>
    </template>

    <template #body>
      <UAlert
        v-if="error"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :description="apiErrorMessage(error)"
      />
      <UTable
        v-else
        :data="fields ?? []"
        :columns="columns"
        :loading="status === 'pending'"
        empty="Nenhum campo personalizado ainda."
        data-testid="fields-table"
      />

      <CustomFieldModal
        v-if="company"
        v-model:open="modal.open"
        :entity="entity"
        :field="modal.field"
        @saved="refresh"
      />
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import { UButton } from '#components'

defineOptions({ name: 'SettingsFieldsPage' })
useHead({ title: 'Campos personalizados | CRM' })

const api = useApi()
const toast = useToast()
const { company } = useCompany()
const canManage = computed(() => company.value?.role === 'owner' || company.value?.role === 'admin')

const entity = ref<FieldEntity>('deal')

const { data: fields, status, error, refresh } = await useAsyncData(
  'settings-fields',
  async () => {
    if (!company.value) return []
    const page = await api.request<Page<CustomField>>(`/companies/${company.value.id}/custom-fields`, {
      query: { entity: entity.value, page_size: 100 }
    })
    return page.results
  },
  { watch: [company, entity] }
)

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

function move(index: number, by: -1 | 1) {
  const ids = fields.value!.map(f => f.id)
  ;[ids[index], ids[index + by]] = [ids[index + by]!, ids[index]!]
  act(() => api.request(`/companies/${company.value!.id}/custom-fields/order`, {
    method: 'PUT',
    body: { entity: entity.value, field_ids: ids }
  }), 'Não foi possível reordenar')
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

const columns: TableColumn<CustomField>[] = [
  { accessorKey: 'name', header: 'Nome', cell: ({ row }) => h('span', { class: 'text-highlighted' }, row.original.name) },
  { accessorKey: 'field_type', header: 'Tipo', cell: ({ row }) => fieldTypeLabel(row.original.field_type) },
  { id: 'options', header: 'Opções', cell: ({ row }) => row.original.options.map(o => o.label).join(', ') || '—' },
  {
    id: 'actions',
    header: '',
    meta: { class: { td: 'text-right' } },
    cell: ({ row }) => canManage.value
      ? h('div', { class: 'flex justify-end gap-1' }, [
          iconButton('i-lucide-arrow-up', `Subir ${row.original.name}`, 'field-up', () => move(row.index, -1), row.index === 0),
          iconButton('i-lucide-arrow-down', `Descer ${row.original.name}`, 'field-down', () => move(row.index, 1), row.index === fields.value!.length - 1),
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
