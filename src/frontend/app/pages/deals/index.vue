<template>
  <UDashboardPanel id="deals">
    <template #header>
      <UDashboardNavbar title="Negócios">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
      <UDashboardToolbar>
        <template #left>
          <DealViewToggle />
        </template>
        <template v-if="company" #right>
          <USelect
            v-model="pipelineChoice"
            :items="pipelineItems"
            :ui="PICKER_UI"
            size="sm"
            class="max-w-72"
            aria-label="Funil"
            data-testid="list-pipeline"
          />
          <UInput
            v-model="search"
            icon="i-lucide-search"
            size="sm"
            placeholder="Buscar por título, pessoa ou empresa"
            aria-label="Buscar negócios"
            class="w-72"
          />
        </template>
      </UDashboardToolbar>
    </template>

    <template #body>
      <UEmpty
        v-if="!company"
        icon="i-lucide-building-2"
        title="Nenhuma empresa"
        description="Você ainda não participa de nenhuma empresa."
      />

      <UAlert
        v-else-if="error"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :description="apiErrorMessage(error)"
      />

      <template v-else>
        <UTable
          :data="data?.results ?? []"
          :columns="columns"
          :loading="status === 'pending'"
          empty="Nenhum negócio encontrado."
          data-testid="deals-table"
        />
        <div v-if="(data?.count ?? 0) > PAGE_SIZE" class="flex justify-end">
          <UPagination v-model:page="page" :total="data!.count" :items-per-page="PAGE_SIZE" />
        </div>
      </template>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { EditPipeline as Pipeline } from '~/components/PipelineEditor.vue'
import { NuxtLink, UBadge, UButton } from '#components'

interface ListDeal {
  id: number
  name: string
  value: string
  status: 'open' | 'won' | 'lost'
  pipeline_id: number
  stage_id: number
  person_name: string | null
  corporation_name: string | null
  owner_name: string | null
  next_activity_at: string | null
  created_at: string
}

defineOptions({ name: 'DealsPage' })
useHead({ title: 'Negócios | CRM' })

const PAGE_SIZE = 20
const STATUS_COLORS = { open: 'neutral', won: 'success', lost: 'error' } as const

const api = useApi()
const { company } = useCompany()

const { data: pipelines } = await useAsyncData(
  'deal-list-pipelines',
  async () => {
    if (!company.value) return []
    const page = await api.request<Page<Pipeline>>(`/companies/${company.value.id}/pipelines`, { query: { page_size: 100 } })
    return page.results
  },
  { watch: [company], default: () => [] }
)

// One pipeline or all of them, remembered apart from the kanban's; an unknown id falls back to all.
const pipelinePick = useCookie<number | 'all'>('crm_deal_list_pipeline', { default: () => 'all' })
const pipelineChoice = computed({
  get: () => pipelines.value.some(p => p.id === pipelinePick.value) ? pipelinePick.value : 'all',
  set: (value) => {
    pipelinePick.value = value
    page.value = 1
  }
})
const pipelineItems = computed(() => [
  { value: 'all' as const, label: 'Todos os funis' },
  ...pipelines.value.map(p => ({ value: p.id, label: p.name }))
])
const stageNames = computed(() => new Map(pipelines.value.flatMap(p => p.stages.map(s => [s.id, { pipeline: p.name, stage: s.name }]))))

const sort = useCookie<string>('crm_deal_list_sort', { default: () => '-created_at' })
const search = ref('')
const term = ref('') // the search, debounced
const page = ref(1)

let timer: ReturnType<typeof setTimeout> | undefined
watch(search, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    term.value = value.trim()
    page.value = 1
  }, 300)
})
onBeforeUnmount(() => clearTimeout(timer))

const { data, status, error } = await useAsyncData(
  'deal-list',
  async () => {
    if (!company.value) return null
    return api.request<Page<ListDeal>>(`/companies/${company.value.id}/deals`, {
      query: {
        search: term.value || undefined,
        pipeline_id: pipelineChoice.value === 'all' ? undefined : pipelineChoice.value,
        ordering: sort.value,
        page: page.value,
        page_size: PAGE_SIZE
      }
    })
  },
  { watch: [company, pipelineChoice, term, sort, page] }
)

// A header that sorts by its field: a first click ascending, the next ones flip it.
function sortable(field: string, label: string): TableColumn<ListDeal>['header'] {
  return () => {
    const icon = sort.value === field ? 'i-lucide-arrow-up' : sort.value === `-${field}` ? 'i-lucide-arrow-down' : 'i-lucide-arrow-up-down'
    return h(UButton, {
      label,
      icon,
      trailing: true,
      color: 'neutral',
      variant: 'ghost',
      size: 'sm',
      class: '-mx-2.5 font-semibold text-highlighted',
      'data-testid': `sort-${field}`,
      onClick: () => {
        sort.value = sort.value === field ? `-${field}` : field
        page.value = 1
      }
    })
  }
}

const columns: TableColumn<ListDeal>[] = [
  {
    accessorKey: 'name',
    header: sortable('name', 'Título'),
    cell: ({ row }) => h(NuxtLink, { to: `/deals/${row.original.id}`, class: 'text-highlighted hover:underline' }, () => row.original.name)
  },
  { accessorKey: 'value', header: sortable('value', 'Valor'), cell: ({ row }) => formatMoney(row.original.value) },
  { accessorKey: 'person_name', header: 'Pessoa', cell: ({ row }) => row.original.person_name ?? '—' },
  { accessorKey: 'corporation_name', header: 'Empresa', cell: ({ row }) => row.original.corporation_name ?? '—' },
  {
    id: 'stage',
    header: 'Etapa',
    cell: ({ row }) => {
      const names = stageNames.value.get(row.original.stage_id)
      if (!names) return '—'
      return pipelineChoice.value === 'all' ? `${names.pipeline} · ${names.stage}` : names.stage
    }
  },
  {
    accessorKey: 'status',
    header: 'Status',
    cell: ({ row }) => h(UBadge, {
      label: STATUS_ITEMS.find(s => s.value === row.original.status)?.label,
      color: STATUS_COLORS[row.original.status],
      variant: 'subtle'
    })
  },
  { accessorKey: 'owner_name', header: 'Responsável', cell: ({ row }) => row.original.owner_name ?? '—' },
  {
    accessorKey: 'next_activity_at',
    header: sortable('next_activity_at', 'Próxima atividade'),
    cell: ({ row }) => row.original.next_activity_at ? formatDate(row.original.next_activity_at) : '—'
  },
  { accessorKey: 'created_at', header: sortable('created_at', 'Criado em'), cell: ({ row }) => formatDate(row.original.created_at) }
]
</script>
