<template>
  <UDashboardPanel id="deal">
    <template #header>
      <UDashboardNavbar :title="data?.deal.name ?? 'Negócio'">
        <template #leading>
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            to="/"
            aria-label="Voltar ao funil"
          />
        </template>
        <template #right>
          <UButton
            v-if="data"
            label="Editar"
            icon="i-lucide-pencil"
            color="neutral"
            variant="outline"
            data-testid="edit-deal"
            @click="openEdit()"
          />
        </template>
      </UDashboardNavbar>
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

      <USkeleton v-else-if="status === 'pending'" class="h-40 w-full" />

      <div v-else-if="data" class="space-y-4">
        <section class="flex flex-wrap items-center justify-between gap-2" data-testid="deal-header">
          <div class="flex items-center gap-2">
            <UIcon name="i-lucide-user" class="size-4 shrink-0 text-muted" />
            <MemberSelect v-model="owner" class="w-56" aria-label="Responsável" data-testid="deal-owner" />
          </div>
          <div class="flex items-center gap-2">
            <template v-if="data.deal.status === 'open'">
              <UButton
                label="Ganho"
                color="success"
                :disabled="saving"
                data-testid="deal-won"
                @click="patchDeal({ status: 'won' }, 'Não foi possível marcar como ganho')"
              />
              <UButton
                label="Perdido"
                color="error"
                :disabled="saving"
                data-testid="deal-lost"
                @click="lostOpen = true"
              />
            </template>
            <template v-else>
              <UBadge
                :label="STATUS_LABELS[data.deal.status]"
                :color="data.deal.status === 'won' ? 'success' : 'error'"
                variant="subtle"
                data-testid="deal-status"
              />
              <UButton
                label="Reabrir"
                icon="i-lucide-rotate-ccw"
                color="neutral"
                variant="outline"
                :disabled="saving"
                data-testid="deal-reopen"
                @click="patchDeal({ status: 'open' }, 'Não foi possível reabrir o negócio')"
              />
            </template>
          </div>
        </section>

        <section class="space-y-2">
          <nav aria-label="Etapas do funil" class="flex" data-testid="stage-bar">
            <button
              v-for="stage in data.pipeline.stages"
              :key="stage.id"
              type="button"
              class="chevron h-9 min-w-0 flex-1 truncate ps-5 pe-3 text-xs font-medium transition-colors first:ps-3 not-first:-ms-2 disabled:cursor-wait"
              :class="isReached(stage) ? 'bg-primary text-inverted hover:bg-primary/85' : 'bg-elevated text-muted hover:bg-accented'"
              :aria-current="stage.id === data.deal.stage_id ? 'step' : undefined"
              :title="`Mover para ${stage.name}`"
              :disabled="saving"
              @click="moveTo(stage)"
            >
              {{ daysIn.has(stage.id) ? `${daysIn.get(stage.id)}d · ${stage.name}` : stage.name }}
            </button>
          </nav>
          <button
            type="button"
            class="text-xs text-muted hover:text-highlighted hover:underline"
            data-testid="change-pipeline"
            @click="pipelineOpen = true"
          >
            {{ data.pipeline.name }} → {{ stageName }}
          </button>
        </section>

        <div class="grid items-start gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <EntityDetails :tags="data.deal.tags" :rows="details" data-testid="deal-details" />

          <UCard data-testid="activities">
            <div class="space-y-4">
              <div class="flex items-center justify-between gap-2">
                <UButton
                  label="Atividade"
                  icon="i-lucide-plus"
                  size="sm"
                  data-testid="new-activity"
                  @click="editActivity(null)"
                />
                <USwitch v-model="expanded" label="Expandir tudo" data-testid="expand-all" />
              </div>

              <section v-if="focus.length" data-testid="focus">
                <h2 class="mb-2 flex items-center gap-1 text-sm font-semibold text-highlighted">
                  <UIcon name="i-lucide-pin" class="size-4 shrink-0 text-primary" />
                  Foco
                </h2>
                <ul class="space-y-2">
                  <DealActivityCard
                    v-for="activity in focus"
                    :key="activity.id"
                    :activity="activity"
                    :expanded="expanded"
                    @open="editActivity"
                    @toggle-done="toggleDone"
                    @toggle-pin="togglePin"
                  />
                </ul>
              </section>

              <CollapsibleSection title="Atividades" :count="openActivities.length" data-testid="open-activities">
                <p v-if="!openActivities.length" class="text-sm text-muted">
                  Nenhuma atividade aberta.
                </p>
                <ul class="space-y-2">
                  <DealActivityCard
                    v-for="activity in openActivities"
                    :key="activity.id"
                    :activity="activity"
                    :expanded="expanded"
                    @open="editActivity"
                    @toggle-done="toggleDone"
                    @toggle-pin="togglePin"
                  />
                </ul>
              </CollapsibleSection>

              <CollapsibleSection title="Histórico" :count="activities.historyCount" data-testid="history">
                <p v-if="!history.length" class="text-sm text-muted">
                  Nada no histórico ainda.
                </p>
                <ul class="space-y-2">
                  <DealActivityCard
                    v-for="activity in history"
                    :key="activity.id"
                    :activity="activity"
                    :expanded="expanded"
                    @open="editActivity"
                    @toggle-done="toggleDone"
                    @toggle-pin="togglePin"
                  />
                </ul>
                <UButton
                  v-if="history.length < activities.historyCount"
                  label="Carregar mais"
                  color="neutral"
                  variant="ghost"
                  size="sm"
                  block
                  class="mt-2"
                  :loading="loadingMore"
                  data-testid="history-more"
                  @click="loadMoreHistory"
                />
              </CollapsibleSection>
            </div>
          </UCard>
        </div>

        <DealPipelineModal
          v-model:open="pipelineOpen"
          :pipeline-id="data.deal.pipeline_id"
          :stage-id="data.deal.stage_id"
          @move="moveToPipeline"
        />

        <DealLostModal
          v-model:open="lostOpen"
          @confirm="(body) => patchDeal({ status: 'lost', ...body }, 'Não foi possível marcar como perdido')"
        />

        <DealEditModal
          v-model:open="editOpen"
          :deal="data.deal"
          :focus="editFocus"
          @saved="refresh()"
        />

        <ActivityModal
          v-model:open="activityOpen"
          :deal-id="data.deal.id"
          :deal-owner-id="data.deal.owner_id"
          :activity="editing"
          @saved="refreshActivities()"
          @deleted="refreshActivities()"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { EditableDeal } from '~/components/DealEditModal.vue'
import type { DetailRow } from '~/components/EntityDetails.vue'
import type { MovePipeline } from '~/components/DealPipelineModal.vue'
import type { Activity } from '~/utils/activities'
import type { StageEntry } from '~/utils/stages'

interface Stage {
  id: number
  name: string
  position: number
}

interface Pipeline {
  id: number
  name: string
  stages: Stage[]
}

interface Deal extends EditableDeal {
  id: number
  name: string
  value: string
  status: 'open' | 'won' | 'lost'
  pipeline_id: number
  stage_id: number
  lost_reason: string
  lost_note: string
  person_id: number | null
  person_name: string | null
  corporation_id: number | null
  corporation_name: string | null
  owner_id: number | null
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
  closed_at: string | null
  created_at: string
}

defineOptions({ name: 'DealPage' })

const STATUS_LABELS: Record<Deal['status'], string> = { open: 'Aberto', won: 'Ganho', lost: 'Perdido' }

const route = useRoute()
const api = useApi()
const toast = useToast()
const reminders = useReminders()
const { company } = useCompany()

const dealId = computed(() => String(route.params.id))

const { data, status, error, refresh } = await useAsyncData(
  () => `deal-${dealId.value}`,
  async () => {
    if (!company.value) return null
    const base = `/companies/${company.value.id}`
    const deal = await api.request<Deal>(`${base}/deals/${dealId.value}`)
    const pipeline = await api.request<Pipeline>(`${base}/pipelines/${deal.pipeline_id}`)
    return { deal, pipeline }
  },
  { watch: [company] }
)

const editOpen = ref(false)
const editFocus = ref<'value'>()

function openEdit(focus?: 'value') {
  editFocus.value = focus
  editOpen.value = true
}

// The funnel's hover summary links its value here as ?edit=value; dropped once used so a reload doesn't reopen it.
onMounted(() => {
  if (route.query.edit !== 'value') return
  openEdit('value')
  void navigateTo({ query: {} }, { replace: true })
})

useHead({ title: () => `${data.value?.deal.name ?? 'Negócio'} | CRM` })

const stageName = computed(() => data.value?.pipeline.stages.find(s => s.id === data.value?.deal.stage_id)?.name ?? '—')

const details = computed((): DetailRow[] => {
  if (!data.value) return []
  const { deal, pipeline } = data.value
  return [
    { label: 'Valor', value: formatMoney(deal.value) },
    { label: 'Status', value: STATUS_LABELS[deal.status] },
    ...(deal.status === 'lost' && deal.lost_reason ? [{ label: 'Motivo da perda', value: deal.lost_reason }] : []),
    ...(deal.status === 'lost' && deal.lost_note ? [{ label: 'Observação da perda', value: deal.lost_note }] : []),
    { label: 'Etapa', value: `${pipeline.name} · ${stageName.value}` },
    { label: 'Empresa', value: deal.corporation_name, to: `/corporations/${deal.corporation_id}` },
    { label: 'Pessoa', value: deal.person_name, to: `/people/${deal.person_id}` },
    { label: 'Criado em', value: formatDate(deal.created_at) }
  ]
})

function isReached(stage: Stage): boolean {
  const current = data.value?.pipeline.stages.find(s => s.id === data.value?.deal.stage_id)
  return !!current && stage.position <= current.position
}

const { data: stageHistory, refresh: refreshStages } = useAsyncData(
  () => `deal-stages-${dealId.value}`,
  async () => company.value
    ? await api.request<StageEntry[]>(`/companies/${company.value.id}/deals/${dealId.value}/stage-history`)
    : [],
  { watch: [company], default: () => [] }
)
// Days in each stage the deal went through, frozen once it's won or lost; computed on load, so it doesn't tick.
const daysIn = computed(() => {
  const closedAt = data.value?.deal.closed_at
  return stageDays(stageHistory.value, closedAt ? new Date(closedAt) : undefined)
})


const HISTORY_PAGE = 20

function activitiesPage(query: Record<string, unknown>) {
  return api.request<Page<Activity>>(`/companies/${company.value!.id}/activities`, { query: { deal_id: dealId.value, ...query } })
}

// The history (done ones, latest first) comes a page at a time; "Carregar mais" appends the next.
// shortcut: open and pinned load up to 100 each; page them too if a deal ever has more.
const { data: activities, refresh: refreshActivities } = useAsyncData(
  () => `deal-activities-${dealId.value}`,
  async () => {
    if (!company.value) return { open: [], pinned: [], history: [], historyCount: 0, historyPage: 0 }
    const [open, pinned, done] = await Promise.all([
      activitiesPage({ done: false, page_size: 100 }),
      activitiesPage({ pinned: true, page_size: 100 }),
      activitiesPage({ done: true, ordering: '-due', page_size: HISTORY_PAGE })
    ])
    return { open: open.results, pinned: pinned.results, history: done.results, historyCount: done.count, historyPage: 1 }
  },
  { watch: [company], default: () => ({ open: [], pinned: [], history: [], historyCount: 0, historyPage: 0 }) }
)

const loadingMore = ref(false)

async function loadMoreHistory() {
  loadingMore.value = true
  try {
    const page = activities.value.historyPage + 1
    const done = await activitiesPage({ done: true, ordering: '-due', page_size: HISTORY_PAGE, page })
    activities.value = { ...activities.value, history: [...activities.value.history, ...done.results], historyCount: done.count, historyPage: page }
  }
  catch (err) {
    toast.add({ title: 'Não foi possível carregar o histórico', description: apiErrorMessage(err), color: 'error' })
  }
  finally {
    loadingMore.value = false
  }
}

// Every card shows its details when on; the sections fold on their own.
const expanded = ref(false)
const openActivities = computed(() => activities.value.open)
const history = computed(() => activities.value.history)
// Pinned ones also stay in their own list; the latest pinned on top.
const focus = computed(() => [...activities.value.pinned].sort((a, b) => b.pinned_at!.localeCompare(a.pinned_at!)))

const activityOpen = ref(false)
const editing = ref<Activity | null>(null)

function editActivity(activity: Activity | null) {
  editing.value = activity
  activityOpen.value = true
}

async function togglePin(activity: Activity) {
  if (!company.value) return
  try {
    await api.request(`/companies/${company.value.id}/activities/${activity.id}`, {
      method: 'PATCH',
      body: { pinned: !activity.pinned_at }
    })
    await refreshActivities()
  }
  catch (err) {
    toast.add({ title: 'Não foi possível fixar a atividade', description: apiErrorMessage(err), color: 'error' })
  }
}

async function toggleDone(activity: Activity) {
  if (!company.value) return
  try {
    await api.request(`/companies/${company.value.id}/activities/${activity.id}`, {
      method: 'PATCH',
      body: { done: !activity.done }
    })
    await refreshActivities()
    void reminders.reload()
  }
  catch (err) {
    toast.add({ title: 'Não foi possível atualizar a atividade', description: apiErrorMessage(err), color: 'error' })
  }
}

const saving = ref(false)
const lostOpen = ref(false)
const pipelineOpen = ref(false)

/** Saves a change to the deal and shows the saved deal; on failure the page keeps what it had. */
async function patchDeal(body: Record<string, unknown>, failure: string) {
  if (!data.value || !company.value || saving.value) return
  saving.value = true
  try {
    const deal = await api.request<Deal>(`/companies/${company.value.id}/deals/${data.value.deal.id}`, {
      method: 'PATCH',
      body
    })
    // useAsyncData data is a shallow ref: replace it, or computed views like the details stay stale.
    data.value = { ...data.value, deal }
  }
  catch (err) {
    toast.add({ title: failure, description: apiErrorMessage(err), color: 'error' })
  }
  finally {
    saving.value = false
  }
}

// Changing it also moves the deal's person and corporation to the new owner (backend rule).
const owner = computed({
  get: () => data.value?.deal.owner_id ?? null,
  set: (ownerId: number | null) => void patchDeal({ owner_id: ownerId }, 'Não foi possível trocar o responsável')
})

async function moveTo(stage: Stage) {
  if (stage.id === data.value?.deal.stage_id) return
  await patchDeal({ stage_id: stage.id }, 'Não foi possível mover o negócio')
  await refreshStages()
}

async function moveToPipeline({ pipeline, stage_id }: { pipeline: MovePipeline, stage_id: number }) {
  await patchDeal({ pipeline_id: pipeline.id, stage_id }, 'Não foi possível mover o negócio')
  // Only once saved: the bar then shows the new pipeline's stages.
  if (data.value?.deal.pipeline_id === pipeline.id) data.value = { ...data.value, pipeline }
  await refreshStages()
}
</script>

<style scoped>
/* Arrow-shaped stages; each one's notch takes the previous one's tip. */
.chevron {
  clip-path: polygon(0 0, calc(100% - 0.625rem) 0, 100% 50%, calc(100% - 0.625rem) 100%, 0 100%, 0.625rem 50%);
}
.chevron:first-child {
  clip-path: polygon(0 0, calc(100% - 0.625rem) 0, 100% 50%, calc(100% - 0.625rem) 100%, 0 100%);
}
</style>
