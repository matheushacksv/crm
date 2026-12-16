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
          <DealFilterMenu
            v-model="filterKey"
            :groups="dealFilters.groups.value"
            :favorites="dealFilters.favorites.value"
            :active="activeFilter"
            @toggle-favorite="dealFilters.toggleFavorite"
            @create="openFilterModal(null)"
            @edit="openFilterModal"
          />
          <UButton
            v-if="sort !== DEFAULT_SORT"
            label="Limpar ordem"
            icon="i-lucide-x"
            color="neutral"
            variant="ghost"
            size="sm"
            data-testid="sort-clear"
            @click="sort = DEFAULT_SORT"
          />
          <UInput
            v-model="search"
            icon="i-lucide-search"
            size="sm"
            placeholder="Buscar por título, pessoa ou empresa"
            aria-label="Buscar negócios"
            class="w-56"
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
        <div v-if="pickedCount" class="flex items-center gap-2" data-testid="selection-bar">
          <span class="text-sm font-medium text-highlighted">
            {{ pickedCount }} {{ pickedCount === 1 ? 'negócio selecionado' : 'negócios selecionados' }}
          </span>
          <UButton label="Limpar seleção" color="neutral" variant="ghost" size="sm" data-testid="selection-clear" @click="clearSelection" />
          <UTooltip :text="pickedCount > MAX_BULK ? `Selecione no máximo ${MAX_BULK} negócios.` : undefined">
            <div class="flex gap-2">
              <UButton
                label="Editar"
                icon="i-lucide-pencil"
                color="neutral"
                variant="outline"
                size="sm"
                :disabled="pickedCount > MAX_BULK"
                data-testid="selection-edit"
                @click="bulkOpen = true"
              />
              <UButton
                :label="confirmDelete ? 'Confirmar exclusão' : 'Excluir'"
                icon="i-lucide-trash-2"
                color="error"
                :variant="confirmDelete ? 'solid' : 'ghost'"
                size="sm"
                :loading="deleting"
                :disabled="pickedCount > MAX_BULK"
                data-testid="selection-delete"
                @click="removePicked"
              />
            </div>
          </UTooltip>
        </div>
        <UTable
          :data="deals"
          :columns="columns"
          :loading="status === 'pending'"
          empty="Nenhum negócio encontrado."
          data-testid="deals-table"
          @scroll.passive="onTableScroll"
        />
        <!-- Scrolling the table loads the next page; the button is there for keyboards and tall screens. -->
        <div v-if="hasMore" class="flex justify-center">
          <UButton
            label="Carregar mais"
            color="neutral"
            variant="ghost"
            size="sm"
            :loading="loadingMore"
            data-testid="load-more"
            @click="loadMore"
          />
        </div>
      </template>

      <DealBulkEditPanel
        v-if="company"
        v-model:open="bulkOpen"
        :count="pickedCount"
        :selection="selection"
        :pipelines="pipelines"
        @saved="refresh"
      />

      <DealFilterModal
        v-if="company"
        v-model:open="filterModal.open"
        :filter="filterModal.filter"
        :members="dealFilters.members.value"
        :stages="allStages"
        scope="list"
        @saved="onFilterSaved"
        @deleted="onFilterDeleted"
      />
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { EditPipeline as Pipeline } from '~/components/PipelineEditor.vue'
import { NuxtLink, UBadge, UButton, UCheckbox } from '#components'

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

const PAGE_SIZE = 50
const MAX_BULK = 1000 // the bulk API's limit
const STATUS_COLORS = { open: 'neutral', won: 'success', lost: 'error' } as const

const api = useApi()
const toast = useToast()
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
  set: (value) => { pipelinePick.value = value }
})
const pipelineItems = computed(() => [
  { value: 'all' as const, label: 'Todos os funis' },
  ...pipelines.value.map(p => ({ value: p.id, label: p.name }))
])
const stageNames = computed(() => new Map(pipelines.value.flatMap(p => p.stages.map(s => [s.id, { pipeline: p.name, stage: s.name }]))))

// The list's own filters (scope "list"), remembered apart from the kanban's; same fallback to the open deals.
const filterKey = useCookie<string>('crm_deal_list_filter', { default: () => DEFAULT_FILTER })
const dealFilters = await useDealFilters('list')
const activeFilter = computed(() => dealFilters.find(filterKey.value) ?? dealFilters.find(DEFAULT_FILTER)!)
// A string, so a reload of the filters that changes nothing doesn't refetch the list.
const conditions = computed(() => JSON.stringify(activeFilter.value.conditions))
const filterModal = reactive<{ open: boolean, filter: SavedFilter | null }>({ open: false, filter: null })
const allStages = computed(() => pipelines.value.flatMap(p => p.stages.map(s => ({ value: s.id, label: `${p.name} · ${s.name}` }))))

function openFilterModal(id: number | null) {
  filterModal.filter = id === null ? null : dealFilters.savedById(id)
  filterModal.open = true
}

async function onFilterSaved(filter: SavedFilter) {
  await dealFilters.refresh()
  filterKey.value = `saved:${filter.id}`
}

async function onFilterDeleted(id: number) {
  await dealFilters.refresh()
  if (filterKey.value === `saved:${id}`) filterKey.value = DEFAULT_FILTER
}

const DEFAULT_SORT = '-created_at'
const sort = useCookie<string>('crm_deal_list_sort', { default: () => DEFAULT_SORT })
const search = ref('')
const term = ref('') // the search, debounced

let timer: ReturnType<typeof setTimeout> | undefined
watch(search, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    term.value = value.trim()
  }, 300)
})
onBeforeUnmount(() => clearTimeout(timer))

const pipelineId = computed(() => pipelineChoice.value === 'all' ? undefined : pipelineChoice.value)

function fetchPage(page: number) {
  return api.request<Page<ListDeal>>(`/companies/${company.value!.id}/deals`, {
    query: {
      search: term.value || undefined,
      pipeline_id: pipelineId.value,
      conditions: conditions.value,
      ordering: sort.value,
      page,
      page_size: PAGE_SIZE
    }
  })
}

// The first page; scrolling appends the next ones to `deals`.
const { data, status, error, refresh } = await useAsyncData(
  'deal-list',
  async () => company.value ? fetchPage(1) : null,
  { watch: [company, pipelineChoice, conditions, term, sort] }
)
const deals = ref<ListDeal[]>(data.value?.results ?? [])
const total = computed(() => data.value?.count ?? 0)
const hasMore = computed(() => deals.value.length < total.value)
const loadingMore = ref(false)
let pagesLoaded = 1

watch(data, (first) => {
  deals.value = first?.results ?? []
  pagesLoaded = 1
  clearSelection()
})

async function loadMore() {
  if (loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  const first = data.value
  try {
    const next = await fetchPage(pagesLoaded + 1)
    if (data.value !== first) return // the list was reloaded meanwhile
    deals.value.push(...next.results)
    pagesLoaded++
  } catch (err) {
    toast.add({ title: 'Não foi possível carregar mais negócios', description: apiErrorMessage(err), color: 'error' })
  } finally {
    loadingMore.value = false
  }
}

// The table scrolls inside the panel, not the page.
function onTableScroll(event: Event) {
  const el = event.target as HTMLElement
  if (el.scrollHeight - el.scrollTop - el.clientHeight < 200) loadMore()
}

// Rows picked one by one, or, once "all" is on, the ones left out of every deal that matches.
const picked = ref(new Set<number>())
const allPicked = ref(false)
const isPicked = (id: number) => allPicked.value !== picked.value.has(id)
const pickedCount = computed(() => allPicked.value ? total.value - picked.value.size : picked.value.size)
const bulkOpen = ref(false)
const confirmDelete = ref(false)
const deleting = ref(false)
watch(pickedCount, () => { confirmDelete.value = false })

function clearSelection() {
  allPicked.value = false
  picked.value = new Set()
}

function togglePicked(id: number) {
  const next = new Set(picked.value)
  if (!next.delete(id)) next.add(id)
  picked.value = next
}

function toggleAll() {
  if (pickedCount.value) return clearSelection()
  allPicked.value = true
  picked.value = new Set()
}

const selection = computed(() => allPicked.value
  ? {
      all: true,
      pipeline_id: pipelineId.value,
      conditions: activeFilter.value.conditions,
      search: term.value || undefined,
      exclude_ids: [...picked.value]
    }
  : { ids: [...picked.value] })

async function removePicked() {
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  deleting.value = true
  try {
    const { count } = await api.request<{ count: number }>(`/companies/${company.value!.id}/deals/bulk-delete`, {
      method: 'POST',
      body: { selection: selection.value }
    })
    toast.add({ title: count === 1 ? '1 negócio excluído' : `${count} negócios excluídos`, color: 'success' })
    await refresh()
  } catch (err) {
    toast.add({ title: 'Não foi possível excluir os negócios', description: apiErrorMessage(err), color: 'error' })
  } finally {
    deleting.value = false
    confirmDelete.value = false
  }
}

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
      }
    })
  }
}

const columns: TableColumn<ListDeal>[] = [
  {
    id: 'select',
    header: () => h(UCheckbox, {
      'modelValue': !pickedCount.value ? false : pickedCount.value === total.value ? true : 'indeterminate',
      'aria-label': 'Selecionar todos',
      'data-testid': 'select-all',
      'onUpdate:modelValue': toggleAll
    }),
    cell: ({ row }) => h(UCheckbox, {
      'modelValue': isPicked(row.original.id),
      'aria-label': `Selecionar ${row.original.name}`,
      'data-testid': 'select-row',
      'onUpdate:modelValue': () => togglePicked(row.original.id)
    })
  },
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
