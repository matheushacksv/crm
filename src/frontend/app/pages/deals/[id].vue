<template>
  <UDashboardPanel id="deal">
    <template #header>
      <UDashboardNavbar :title="data?.deal.name ?? 'Negócio'">
        <template v-if="data" #title>
          <UInput
            v-if="editingName"
            v-model="nameDraft"
            autofocus
            aria-label="Título do negócio"
            class="w-full max-w-md"
            @keydown.enter="saveName"
            @keydown.esc="editingName = false"
            @blur="saveName"
          />
          <button
            v-else
            type="button"
            class="truncate rounded px-1 -mx-1 text-left hover:bg-elevated"
            title="Clique para editar"
            data-testid="deal-name"
            @click="startNameEdit"
          >
            {{ data.deal.name }}
          </button>
        </template>
        <template #leading>
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            to="/"
            aria-label="Voltar ao funil"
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

      <USkeleton v-else-if="status === 'pending' && !data" class="h-40 w-full" />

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
          <nav aria-label="Etapas do funil" class="flex overflow-hidden rounded-full" data-testid="stage-bar">
            <button
              v-for="stage in data.pipeline.stages"
              :key="stage.id"
              type="button"
              class="chevron h-8 min-w-0 flex-1 truncate ps-5 pe-3 text-xs font-medium transition-colors first:ps-3 not-first:-ms-2 disabled:cursor-wait"
              :class="stageClass(stage)"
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
          <div class="space-y-4">
            <UCard :ui="{ body: 'p-0 sm:p-0' }" data-testid="deal-card">
              <div class="divide-y divide-default">
                <SidebarSection
                  v-if="highlight"
                  title="Destaque"
                  highlight
                  :can-filter="false"
                  :can-edit="false"
                  data-testid="highlight"
                >
                  <DealStandardSection
                    v-if="highlight.standard.length"
                    :deal="data.deal"
                    :pipeline-name="data.pipeline.name"
                    :stage-name="stageName"
                    :keys="highlight.standard"
                    :required-keys="highlight.requiredStandard"
                    :required-for="highlight.nextStage"
                    @saved="refresh()"
                  />
                  <CustomFieldsSection
                    v-if="highlight.custom.length"
                    title="Destaque"
                    bare
                    :fields="highlight.custom"
                    :values="data.deal.custom_fields"
                    :endpoint="`${baseUrl}/deals/${dealId}`"
                    :required-keys="highlight.requiredCustom"
                    :required-for="highlight.nextStage"
                    @saved="refresh()"
                  />
                </SidebarSection>
                <template v-for="key in sectionKeys" :key="key">
                  <DealStandardSection
                    v-if="key === 'deal'"
                    :deal="data.deal"
                    :pipeline-name="data.pipeline.name"
                    :stage-name="stageName"
                    :edit-value="editValue"
                    data-testid="deal-details"
                    @saved="refresh()"
                  />
                  <CustomFieldsSection
                    v-else-if="key === 'details'"
                    :section-key="key"
                    title="Detalhes"
                    :fields="sections[key]!.fields"
                    :values="data.deal.custom_fields"
                    :endpoint="`${baseUrl}/deals/${dealId}`"
                    @saved="refresh()"
                  />
                  <CustomFieldsSection
                    v-else-if="key.startsWith('group:')"
                    :section-key="key"
                    :title="sections[key]!.name"
                    :fields="sections[key]!.fields"
                    :values="data.deal.custom_fields"
                    :endpoint="`${baseUrl}/deals/${dealId}`"
                    counter
                    data-testid="fields-group"
                    @saved="refresh()"
                  />
                  <PersonSection v-else-if="key === 'person' && data.person" :person="data.person" data-testid="deal-person" @saved="refresh()" />
                  <CorporationSection v-else-if="key === 'corporation' && data.corporation" :corporation="data.corporation" data-testid="deal-corporation" @saved="refresh()" />
                </template>
              </div>
            </UCard>

          </div>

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

        <DealRequiredFieldsModal
          v-if="requiredMove"
          v-model:open="requiredOpen"
          :deal-id="data.deal.id"
          :stage-id="requiredMove.stage_id"
          :pipeline-id="requiredMove.pipeline_id"
          @moved="onRequiredMoved"
        />

        <DealLostModal
          v-model:open="lostOpen"
          @confirm="(body) => patchDeal({ status: 'lost', ...body }, 'Não foi possível marcar como perdido')"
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
import type { DealCorporation } from '~/components/CorporationSection.vue'
import type { MovePipeline } from '~/components/DealPipelineModal.vue'
import type { DealPerson } from '~/components/PersonSection.vue'
import type { Activity } from '~/utils/activities'
import type { StageEntry } from '~/utils/stages'
import type { CustomField, FieldEntity, FieldGroup, StandardRule } from '~/utils/customFields'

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

interface Deal {
  id: number
  name: string
  value: string
  status: 'open' | 'won' | 'lost'
  pipeline_id: number
  stage_id: number
  lost_reason: string
  lost_reason_detail: string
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
  custom_fields: Record<string, unknown>
}

defineOptions({ name: 'DealPage' })

const STATUS_LABELS: Record<Deal['status'], string> = { open: 'Aberto', won: 'Ganho', lost: 'Perdido' }

const route = useRoute()
const api = useApi()
const toast = useToast()
const reminders = useReminders()
const { company } = useCompany()
const { layout } = useDealSidebar()
// Watched by id: saving the layout replaces the company object, which must not reload the deal.
const companyId = computed(() => company.value?.id)

const dealId = computed(() => String(route.params.id))

const { data, status, error, refresh } = await useAsyncData(
  () => `deal-${dealId.value}`,
  async () => {
    if (!company.value) return null
    const base = `/companies/${company.value.id}`
    const deal = await api.request<Deal>(`${base}/deals/${dealId.value}`)
    const fieldQuery = (entity: FieldEntity) => ({ query: { entity, page_size: 100 } })
    const fields = (entity: FieldEntity) => api.request<Page<CustomField>>(`${base}/custom-fields`, fieldQuery(entity))
    const groups = (entity: FieldEntity) => api.request<Page<FieldGroup>>(`${base}/custom-field-groups`, fieldQuery(entity))
    function linked<T>(resource: string, id: number | null) {
      return id ? api.request<T>(`${base}/${resource}/${id}`) : null
    }
    const [pipeline, dealFields, dealGroups, standard, person, corporation] = await Promise.all([
      api.request<Pipeline>(`${base}/pipelines/${deal.pipeline_id}`),
      fields('deal'), groups('deal'),
      api.request<StandardRule[]>(`${base}/custom-fields/standard`),
      linked<DealPerson>('people', deal.person_id), linked<DealCorporation>('corporations', deal.corporation_id)
    ])
    return {
      deal,
      pipeline,
      standard,
      deal_fields: dealFields.results,
      deal_groups: dealGroups.results,
      person,
      corporation
    }
  },
  { watch: [companyId] }
)

const baseUrl = computed(() => `/companies/${company.value?.id}`)

// A custom deal field appears only in its stages.
const dealFields = computed(() => data.value?.deal_fields.filter(f => f.all_stages || f.stage_ids.includes(data.value!.deal.stage_id)) ?? [])

// The movable sections that exist for this deal, by key, in default order: Negócio, Detalhes (the ungrouped fields, always
// there as the "no custom fields" hint), one per field group with fields, Pessoa and Empresa.
const sections = computed(() => {
  const ungrouped = dealFields.value.filter(f => f.group_id === null)
  const found: Record<string, { name: string, fields: CustomField[] }> = {}
  if (ungrouped.length || !dealFields.value.length) found.details = { name: 'Detalhes', fields: ungrouped }
  for (const group of groupedFields(dealFields.value, data.value?.deal_groups ?? [])) found[`group:${group.id}`] = group
  return found
})

// The company's saved order applies; sections it doesn't list come after the listed ones, in default order.
const sectionKeys = computed(() => applyOrder(
  ['deal', ...Object.keys(sections.value), ...(data.value?.person ? ['person'] : []), ...(data.value?.corporation ? ['corporation'] : [])],
  layout.value.sections
))
provide(DEAL_SECTIONS, sectionKeys)

// Destaque: the important fields, then the ones required to enter the next stage (as a blank deal would miss them).
// Unlike the sections below, the custom fields of the next stage count even if they don't show in this one yet.
const highlight = computed(() => {
  if (!data.value) return null
  const { deal, pipeline, standard, deal_fields: allFields } = data.value
  const current = pipeline.stages.find(s => s.id === deal.stage_id)
  const next = pipeline.stages.filter(s => s.position > (current?.position ?? 0)).sort((a, b) => a.position - b.position)[0]
  const needed = next ? missingRequired(BLANK_DEAL, next.id, allFields, standard) : { standard: [], custom: [] }
  const important = new Set(standard.filter(r => r.is_important).map(r => r.key))
  const standardKeys = STANDARD_ORDER.filter(key => important.has(key) || needed.standard.includes(key))
  const custom = [...dealFields.value.filter(f => f.is_important), ...needed.custom]
  const fields = custom.filter((f, i) => custom.indexOf(f) === i)
  if (!standardKeys.length && !fields.length) return null
  return {
    standard: standardKeys,
    custom: fields,
    requiredStandard: needed.standard,
    requiredCustom: needed.custom.map(f => f.key),
    nextStage: next?.name
  }
})

// The funnel's hover summary links its value here as ?edit=value; dropped once used so a reload doesn't reopen it.
const editValue = route.query.edit === 'value'
onMounted(() => {
  if (editValue) void navigateTo({ query: {} }, { replace: true })
})

useHead({ title: () => `${data.value?.deal.name ?? 'Negócio'} | CRM` })

const stageName = computed(() => data.value?.pipeline.stages.find(s => s.id === data.value?.deal.stage_id)?.name ?? '—')

function isReached(stage: Stage): boolean {
  const current = data.value?.pipeline.stages.find(s => s.id === data.value?.deal.stage_id)
  return !!current && stage.position <= current.position
}

// Stages up to the current one are solid green (brand-700: white text reads on it in both themes), the rest grey.
function stageClass(stage: Stage): string {
  return isReached(stage) ? 'bg-brand-700 text-white hover:bg-brand-700/85' : 'bg-accented/70 text-muted hover:bg-accented'
}

const { data: stageHistory, refresh: refreshStages } = useAsyncData(
  () => `deal-stages-${dealId.value}`,
  async () => company.value
    ? await api.request<StageEntry[]>(`/companies/${company.value.id}/deals/${dealId.value}/stage-history`)
    : [],
  { watch: [companyId], default: () => [] }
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
  { watch: [companyId], default: () => ({ open: [], pinned: [], history: [], historyCount: 0, historyPage: 0 }) }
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
const editingName = ref(false)
const nameDraft = ref('')

function startNameEdit() {
  nameDraft.value = data.value?.deal.name ?? ''
  editingName.value = true
}

// Enter saves and the blur that follows finds the edit already closed. A blank or unchanged title is dropped.
async function saveName() {
  if (!editingName.value) return
  editingName.value = false
  const name = nameDraft.value.trim()
  if (name && name !== data.value?.deal.name) await patchDeal({ name }, 'Não foi possível renomear o negócio')
}
const lostOpen = ref(false)
const pipelineOpen = ref(false)
const requiredOpen = ref(false)
const requiredMove = ref<{ stage_id: number, pipeline_id?: number } | null>(null)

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
    // A move into a stage with empty required fields asks for them instead of failing.
    if (body.stage_id !== undefined && isRequiredFieldsError(err)) {
      requiredMove.value = { stage_id: body.stage_id as number, pipeline_id: body.pipeline_id as number | undefined }
      requiredOpen.value = true
    }
    else toast.add({ title: failure, description: apiErrorMessage(err), color: 'error' })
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

// The modal moved the deal: reload it (and the pipeline it is now in).
async function onRequiredMoved() {
  await Promise.all([refresh(), refreshStages()])
}

async function moveToPipeline({ pipeline, stage_id }: { pipeline: MovePipeline, stage_id: number }) {
  await patchDeal({ pipeline_id: pipeline.id, stage_id }, 'Não foi possível mover o negócio')
  // Only once saved: the bar then shows the new pipeline's stages.
  if (data.value?.deal.pipeline_id === pipeline.id) data.value = { ...data.value, pipeline }
  await refreshStages()
}
</script>

<style scoped>
/* Arrow-shaped stages; each one's notch takes the previous one's tip, leaving a thin gap as the separator.
   The bar's rounded ends come from the nav. */
.chevron {
  clip-path: polygon(0 0, calc(100% - 0.625rem) 0, 100% 50%, calc(100% - 0.625rem) 100%, 0 100%, 0.625rem 50%);
}
.chevron:first-child {
  clip-path: polygon(0 0, calc(100% - 0.625rem) 0, 100% 50%, calc(100% - 0.625rem) 100%, 0 100%);
}
.chevron:last-child {
  clip-path: polygon(0 0, 100% 0, 100% 100%, 0 100%, 0.625rem 50%);
}
</style>
