<template>
  <UDashboardPanel id="funnel">
    <template #header>
      <UDashboardNavbar title="Negócios">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template v-if="company && !editing" #right>
          <UFieldGroup size="sm">
            <USelect
              v-model:open="pickerOpen"
              :model-value="pipeline?.id"
              :items="pipelines"
              value-key="id"
              label-key="name"
              :ui="PICKER_UI"
              size="sm"
              class="max-w-72"
              aria-label="Funil"
              data-testid="pipeline-picker"
              @update:model-value="pipelineId = $event"
            >
              <template v-if="canCustomize" #content-bottom>
                <div class="border-t border-default p-1">
                  <UButton
                    label="Criar funil"
                    icon="i-lucide-plus"
                    color="neutral"
                    variant="ghost"
                    size="sm"
                    block
                    class="justify-start"
                    data-testid="pipeline-create"
                    @click="pickerOpen = false; editing = 'new'"
                  />
                </div>
              </template>
            </USelect>
            <UTooltip v-if="canCustomize && pipeline" text="Editar funil">
              <UButton
                icon="i-lucide-pencil"
                color="neutral"
                variant="outline"
                aria-label="Editar funil"
                data-testid="edit-pipeline"
                @click="editing = 'edit'"
              />
            </UTooltip>
          </UFieldGroup>
          <DealFilterMenu
            v-model="filterKey"
            :groups="dealFilters.groups.value"
            :favorites="dealFilters.favorites.value"
            :active="activeFilter"
            @toggle-favorite="dealFilters.toggleFavorite"
            @create="openFilterModal(null)"
            @edit="openFilterModal"
          />
          <UDropdownMenu v-if="canCustomize" :items="menuItems" :content="{ align: 'end' }">
            <UButton
              icon="i-lucide-ellipsis-vertical"
              color="neutral"
              variant="ghost"
              aria-label="Mais opções"
              data-testid="funnel-menu"
            />
          </UDropdownMenu>
        </template>
      </UDashboardNavbar>
      <UDashboardToolbar v-if="!editing">
        <template #left>
          <DealViewToggle />
        </template>
        <template v-if="company" #right>
          <USelect
            v-model="sort"
            :items="SORT_ITEMS"
            :ui="PICKER_UI"
            icon="i-lucide-arrow-up-down"
            size="sm"
            class="max-w-72"
            :class="sort !== DEFAULT_SORT && PICKER_ACTIVE"
            aria-label="Ordenar negócios"
            data-testid="deal-sort"
          >
            <span class="truncate">{{ sort === DEFAULT_SORT ? 'Ordem' : SORT_ITEMS.find(s => s.value === sort)?.label ?? 'Ordem' }}</span>
          </USelect>
          <UTooltip v-if="sort !== DEFAULT_SORT" text="Limpar ordem">
            <UButton
              icon="i-lucide-x"
              color="neutral"
              variant="ghost"
              size="sm"
              aria-label="Limpar ordem"
              data-testid="sort-clear"
              @click="sort = DEFAULT_SORT"
            />
          </UTooltip>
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

      <PipelineEditor
        v-else-if="editing === 'new' || (editing && pipeline)"
        :pipeline="editing === 'new' ? null : pipeline"
        :can-delete="pipelines.length > 1"
        @close="editing = null"
        @saved="refreshNuxtData('funnel-pipelines')"
        @created="onCreated"
        @duplicated="showPipeline"
        @deleted="editing = null; showPipeline(null)"
      />

      <template v-else>
        <UAlert
          v-if="error || boardError"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="apiErrorMessage(error || boardError)"
        />

        <!-- Only on a first load or a pipeline/filter switch: refetches of the same board stay quiet. -->
        <USkeleton
          v-else-if="(status === 'pending' && !pipelines.length) || (boardStatus === 'pending' && board?.shows !== `${pipeline?.id} ${conditions}`)"
          class="h-64 w-full"
        />

        <div v-else class="flex min-h-0 flex-1 gap-2 overflow-x-auto pb-2">
          <section
            v-for="stage in pipeline?.stages ?? []"
            :key="stage.id"
            class="group flex min-h-0 min-w-40 flex-1 basis-0 flex-col gap-2 rounded-xl bg-elevated/50 p-2 transition-shadow dark:bg-white/[0.02]"
            :class="overStage === stage.id ? 'ring-2 ring-primary' : ''"
            data-testid="stage-column"
            @dragover.prevent="overStage = stage.id"
            @dragleave="overStage = null"
            @drop.prevent="onDrop(stage.id)"
          >
            <header>
              <h2 class="truncate text-sm font-semibold text-highlighted" :title="stage.name">
                {{ stage.name }}
              </h2>
              <p class="truncate text-xs text-muted" data-testid="stage-summary">
                {{ summaryText(stage.id) }}
              </p>
            </header>

            <!-- Shown on hover (and on keyboard focus); always takes its space so cards don't jump. -->
            <UButton
              icon="i-lucide-plus"
              color="neutral"
              variant="soft"
              size="xs"
              block
              :aria-label="`Novo negócio em ${stage.name}`"
              class="opacity-0 transition-opacity group-hover:opacity-60 hover:opacity-100 focus-visible:opacity-100"
              data-testid="stage-add"
              @click="openCreate(stage.id)"
            />

            <div class="scrollbar-none flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto" data-testid="stage-cards">
              <NuxtLink
                v-for="deal in dealsByStage.get(stage.id) ?? []"
                :key="deal.id"
                :to="`/deals/${deal.id}`"
                draggable="true"
                class="relative block cursor-grab rounded-lg border p-2.5 shadow-xs active:cursor-grabbing [&>p:last-of-type]:pe-8"
                :class="[
                  dragging === deal.id ? 'opacity-50' : '',
                  rotting(deal, stage) ? 'border-error bg-error/10' : 'border-default bg-default hover:border-primary/40 dark:bg-white/[0.03]'
                ]"
                :data-rotting="rotting(deal, stage) || undefined"
                data-testid="deal-card"
                @mouseenter="dragging === null && hoverCard?.enter(deal)"
                @mouseleave="hoverCard?.leave()"
                @dragstart="onDragStart($event, deal)"
                @dragend="dragging = null"
              >
                <span
                  v-if="rotting(deal, stage)"
                  class="absolute end-1.5 top-1.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-error px-1 text-xs font-semibold text-white"
                  :title="`Parado há ${idleDays(deal)} dias`"
                  :aria-label="`Parado há ${idleDays(deal)} dias`"
                  data-testid="deal-card-idle"
                >{{ idleDays(deal) }}</span>
                <!-- Tag colors as thin bars; the names are in the hover summary. -->
                <div
                  v-if="layout.card.includes('tags') && deal.tags.length"
                  class="mb-1.5 flex flex-wrap gap-1"
                  :class="rotting(deal, stage) ? 'pe-6' : ''"
                  data-testid="deal-card-tags"
                >
                  <span
                    v-for="tag in deal.tags"
                    :key="tag.id"
                    class="h-1.5 w-6 rounded-full"
                    :style="{ backgroundColor: tag.color }"
                    :aria-label="`Etiqueta ${tag.name}`"
                    role="img"
                  />
                </div>
                <p class="text-sm font-medium break-words text-highlighted" :class="rotting(deal, stage) ? 'pe-6' : ''">
                  {{ deal.name }}
                </p>
                <UBadge
                  v-if="deal.status !== 'open'"
                  :label="deal.status === 'won' ? 'Ganho' : 'Perdido'"
                  :color="deal.status === 'won' ? 'success' : 'error'"
                  variant="subtle"
                  size="sm"
                  class="mt-1"
                  data-testid="deal-card-status"
                />
                <template v-for="field in layout.card" :key="field">
                  <p v-if="field === 'contact' && dealContact(deal)" class="truncate text-xs text-muted">
                    {{ dealContact(deal) }}
                  </p>
                  <p v-else-if="field === 'owner' && deal.owner_name" class="mt-1 flex items-center gap-1 text-xs text-muted">
                    <UIcon name="i-lucide-user" class="shrink-0" />
                    <span class="truncate">{{ deal.owner_name }}</span>
                  </p>
                  <p v-else-if="field === 'value'" class="mt-1 text-xs font-medium text-default">
                    {{ formatMoney(deal.value) }}
                  </p>
                </template>
                <div class="absolute end-1.5 bottom-1.5">
                  <DealActivityIcon :deal="deal" @open="hoverCard?.close()" />
                </div>
              </NuxtLink>
            </div>
          </section>
        </div>

      </template>

      <DealRequiredFieldsModal
        v-if="requiredMove"
        v-model:open="requiredOpen"
        :deal-id="requiredMove.dealId"
        :stage-id="requiredMove.stageId"
        @moved="refreshNuxtData('funnel-board')"
      />
      <DealCreateModal
        v-if="pipeline && createStage !== null"
        v-model:open="createOpen"
        :pipeline-id="pipeline.id"
        :stage-id="createStage"
        @created="refreshNuxtData('funnel-board')"
      />
      <DealFilterModal
        v-model:open="filterModal.open"
        :filter="filterModal.filter"
        :members="dealFilters.members.value"
        :stages="allStages"
        scope="funnel"
        @saved="onFilterSaved"
        @deleted="onFilterDeleted"
      />
      <DealCardSettingsModal v-if="canCustomize" v-model:open="settingsOpen" />
      <DealHoverCard ref="hoverCard" :fields="layout.tooltip" />
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { BoardDeal as Deal } from '~/utils/dealCard'
import type { EditPipeline as Pipeline } from '~/components/PipelineEditor.vue'


interface StageSummary {
  stage_id: number
  count: number
  total_value: string
}

useHead({ title: 'Negócios | CRM' })

const api = useApi()
const toast = useToast()

const createOpen = ref(false)
const createStage = ref<number | null>(null)

function openCreate(stageId: number) {
  createStage.value = stageId
  createOpen.value = true
}
const { company } = useCompany()

const layout = computed(() => company.value?.deal_card ?? DEFAULT_DEAL_CARD)
const canCustomize = computed(() => company.value?.role === 'owner' || company.value?.role === 'admin')
const settingsOpen = ref(false)
const menuItems = [{ label: 'Mudar layout dos cards', icon: 'i-lucide-layout-template', onSelect: () => { settingsOpen.value = true } }]
const hoverCard = useTemplateRef('hoverCard')

const { data: pipelines, status, error } = await useAsyncData(
  'funnel-pipelines',
  async () => {
    if (!company.value) return []
    const page = await api.request<Page<Pipeline>>(`/companies/${company.value.id}/pipelines`, { query: { page_size: 100 } })
    return page.results
  },
  { watch: [company], default: () => [] }
)

// The picked pipeline sticks across visits; an unknown id (another company, deleted) falls back to the first.
const pipelineId = useCookie<number | null>('crm_pipeline', { default: () => null })
const pipeline = computed(() => pipelines.value.find(p => p.id === pipelineId.value) ?? pipelines.value[0] ?? null)

// The pencil (or "Criar funil": a new, unsaved pipeline) turns the board into the stage editor, without deals,
// until it saves or cancels.
const editing = ref<'edit' | 'new' | null>(null)
const pickerOpen = ref(false)

// A new pipeline exists once created: show it, and if saving its stages failed the editor stays open on it.
async function onCreated(id: number) {
  await showPipeline(id)
  if (editing.value === 'new') editing.value = 'edit'
}

// After a duplicate the board (and the open editor) move to the copy; after a delete, to the first pipeline.
async function showPipeline(id: number | null) {
  pipelineId.value = id
  await refreshNuxtData('funnel-pipelines')
}

// The filter sticks across visits; an unknown key (another company's user, a deleted filter) falls back to the open deals.
const filterKey = useCookie<string>('crm_deal_filter', { default: () => DEFAULT_FILTER })
const dealFilters = await useDealFilters('funnel')
const activeFilter = computed(() => dealFilters.find(filterKey.value) ?? dealFilters.find(DEFAULT_FILTER)!)
const filterModal = reactive<{ open: boolean, filter: SavedFilter | null }>({ open: false, filter: null })
// Stage conditions may be used on any pipeline: every stage, named with its pipeline.
const allStages = computed(() => pipelines.value.flatMap(p => p.stages.map(s => ({ value: s.id, label: `${p.name} · ${s.name}` }))))

function openFilterModal(id: number | null) {
  filterModal.filter = id === null ? null : dealFilters.savedById(id)
  filterModal.open = true
}

// A saved filter is applied at once; deleting the active one goes back to the open deals.
async function onFilterSaved(filter: SavedFilter) {
  await dealFilters.refresh()
  filterKey.value = `saved:${filter.id}`
}

async function onFilterDeleted(id: number) {
  await dealFilters.refresh()
  if (filterKey.value === `saved:${id}`) filterKey.value = DEFAULT_FILTER
}

// A string, so a reload of the filters that changes nothing doesn't refetch the board.
const conditions = computed(() => JSON.stringify(activeFilter.value.conditions))

// Order of the cards inside each column; remembered like the pipeline and the filter.
const SORT_ITEMS = [
  { value: 'next_activity_at', label: 'Próxima atividade: mais próxima' },
  { value: '-next_activity_at', label: 'Próxima atividade: mais distante' },
  { value: '-value', label: 'Valor: maior primeiro' },
  { value: 'value', label: 'Valor: menor primeiro' },
  { value: '-created_at', label: 'Criação: mais novos primeiro' },
  { value: 'created_at', label: 'Criação: mais antigos primeiro' },
  { value: '-updated_at', label: 'Atualização: mais recentes' },
  { value: 'updated_at', label: 'Atualização: parados há mais tempo' }
]
const DEFAULT_SORT = '-created_at'
const sort = useCookie<string>('crm_deal_sort', { default: () => DEFAULT_SORT })

// shortcut: loads the 100 first matching deals in the chosen order; columns need paging past that.
// The summary counts every deal, so the column header stays right.
const { data: board, status: boardStatus, error: boardError } = await useAsyncData(
  'funnel-board',
  async () => {
    if (!company.value || !pipeline.value) return null
    const url = `/companies/${company.value.id}/deals`
    const query = { pipeline_id: pipeline.value.id, conditions: conditions.value }
    const [deals, summary] = await Promise.all([
      api.request<Page<Deal>>(url, { query: { ...query, ordering: sort.value, page_size: 100 } }),
      api.request<StageSummary[]>(`${url}/summary`, { query })
    ])
    return { shows: `${pipeline.value.id} ${query.conditions}`, deals: deals.results, summary }
  },
  { watch: [pipeline, conditions, sort] }
)

// Won and lost deals never stagnate.
const rotting = (deal: Deal, stage: Pipeline['stages'][number]) => isRotting(deal, deal.status === 'open' ? stage.rotting_days : null)

const dealsByStage = computed(() => {
  const groups = new Map<number, Deal[]>()
  for (const deal of board.value?.deals ?? []) {
    groups.set(deal.stage_id, [...(groups.get(deal.stage_id) ?? []), deal])
  }
  return groups
})

function summaryText(stageId: number): string {
  const row = board.value?.summary.find(s => s.stage_id === stageId)
  const count = row?.count ?? 0
  return `${count} ${count === 1 ? 'negócio' : 'negócios'} · ${formatMoney(row?.total_value ?? 0)}`
}


// shortcut: native drag and drop has no touch support; the deal page's stage bar covers phones.
const dragging = ref<number | null>(null)
const overStage = ref<number | null>(null)

function onDragStart(event: DragEvent, deal: Deal) {
  dragging.value = deal.id
  hoverCard.value?.close()
  // Firefox only starts a drag when data is set.
  event.dataTransfer?.setData('text/plain', String(deal.id))
}

async function onDrop(stageId: number) {
  const deal = board.value?.deals.find(d => d.id === dragging.value)
  dragging.value = null
  overStage.value = null
  if (!deal || !company.value || deal.stage_id === stageId) return

  const from = deal.stage_id
  deal.stage_id = stageId // optimistic: the card moves at once
  moving.value = true
  try {
    await api.request(`/companies/${company.value.id}/deals/${deal.id}`, {
      method: 'PATCH',
      body: { stage_id: stageId }
    })
    await refreshNuxtData('funnel-board')
  }
  catch (err) {
    deal.stage_id = from
    if (isRequiredFieldsError(err)) {
      requiredMove.value = { dealId: deal.id, stageId }
      requiredOpen.value = true
    }
    else toast.add({ title: 'Não foi possível mover o negócio', description: apiErrorMessage(err), color: 'error' })
  }
  finally {
    moving.value = false
  }
}

// Other users' changes arrive as events: refetch quietly, but never under the editor, a drag or a move
// being saved (a stale refetch would jump the card back); those catch up once they end.
const moving = ref(false)
const requiredOpen = ref(false)
const requiredMove = ref<{ dealId: number, stageId: number } | null>(null)
const busy = computed(() => editing.value !== null || dragging.value !== null || moving.value || requiredOpen.value)
const stale = { pipelines: false, board: false }
let debounce: ReturnType<typeof setTimeout> | undefined

function refreshStale() {
  if (busy.value) return
  // The board refetches by itself when the pipelines do (it watches the picked one).
  if (stale.pipelines) void refreshNuxtData('funnel-pipelines')
  else if (stale.board) void refreshNuxtData('funnel-board')
  stale.pipelines = stale.board = false
}

useRealtime((event) => {
  if (event.kind === 'deal') stale.board = true
  else if (event.kind === 'pipeline' || event.kind === 'resync') stale.pipelines = true
  else return
  clearTimeout(debounce)
  debounce = setTimeout(refreshStale, 300) // a burst (a pipeline save) becomes one refetch
})
watch(busy, refreshStale)
onBeforeUnmount(() => clearTimeout(debounce))
</script>
