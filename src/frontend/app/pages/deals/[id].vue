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

      <template v-else-if="data">
        <section class="space-y-2">
          <p class="text-xs text-muted">
            {{ data.pipeline.name }}
          </p>
          <nav aria-label="Etapas do funil" class="flex gap-1" data-testid="stage-bar">
            <button
              v-for="stage in data.pipeline.stages"
              :key="stage.id"
              type="button"
              class="h-9 min-w-0 flex-1 truncate rounded-sm px-2 text-xs font-medium transition-colors first:rounded-s-lg last:rounded-e-lg disabled:cursor-wait"
              :class="isReached(stage) ? 'bg-primary text-inverted hover:bg-primary/85' : 'bg-elevated text-muted hover:bg-accented'"
              :aria-current="stage.id === data.deal.stage_id ? 'step' : undefined"
              :title="`Mover para ${stage.name}`"
              :disabled="saving"
              @click="moveTo(stage)"
            >
              {{ stage.name }}
            </button>
          </nav>
        </section>

        <UCard>
          <dl class="grid gap-4 sm:grid-cols-2">
            <div v-for="row in details" :key="row.label">
              <dt class="text-xs text-muted">
                {{ row.label }}
              </dt>
              <dd class="text-sm text-highlighted">
                {{ row.value || '—' }}
              </dd>
            </div>
          </dl>
        </UCard>

        <UCard data-testid="activities">
          <template #header>
            <div class="flex items-center justify-between gap-2">
              <h2 class="font-semibold text-highlighted">
                Atividades
              </h2>
              <UButton
                label="Agendar atividade"
                icon="i-lucide-plus"
                size="sm"
                data-testid="new-activity"
                @click="editActivity(null)"
              />
            </div>
          </template>

          <p v-if="!activities?.length" class="text-sm text-muted">
            Nenhuma atividade ainda.
          </p>

          <section v-for="group in activityGroups" :key="group.label" class="not-first:mt-4">
            <h3 class="text-xs font-medium text-muted">
              {{ group.label }}
            </h3>
            <ul class="divide-y divide-default">
              <li
                v-for="activity in group.items"
                :key="activity.id"
                class="flex items-center gap-3 py-2"
                data-testid="activity-row"
              >
                <UCheckbox
                  :model-value="activity.done"
                  :aria-label="activity.done ? 'Reabrir atividade' : 'Concluir atividade'"
                  data-testid="activity-done"
                  @update:model-value="toggleDone(activity)"
                />
                <UIcon :name="activityIcon(activity.type.icon)" :title="activity.type.name" class="size-4 shrink-0 text-muted" />
                <button
                  type="button"
                  class="min-w-0 flex-1 truncate text-start text-sm hover:underline"
                  :class="activity.done ? 'text-muted line-through' : 'text-highlighted'"
                  @click="editActivity(activity)"
                >
                  {{ activity.subject }}
                </button>
                <UBadge
                  v-if="activity.priority"
                  :label="PRIORITY_LABELS[activity.priority]"
                  :color="activity.priority === 'high' ? 'error' : 'neutral'"
                  variant="subtle"
                  size="sm"
                />
                <span v-if="activity.owner_name" class="hidden truncate text-xs text-muted sm:inline">
                  {{ activity.owner_name }}
                </span>
                <span
                  class="shrink-0 text-xs"
                  :class="activity.done ? 'text-muted' : DUE_CLASSES[dueStatus(activity.due_date, activity.due_time)]"
                  data-testid="activity-due"
                >
                  {{ formatDue(activity.due_date, activity.due_time) }}
                </span>
              </li>
            </ul>
          </section>
        </UCard>

        <ActivityModal
          v-model:open="activityOpen"
          :deal-id="data.deal.id"
          :deal-owner-id="data.deal.owner_id"
          :activity="editing"
          @saved="refreshActivities()"
          @deleted="refreshActivities()"
        />
      </template>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { Activity } from '~/utils/activities'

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
  person_name: string | null
  corporation_name: string | null
  owner_id: number | null
  owner_name: string | null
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

const { data, status, error } = await useAsyncData(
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

useHead({ title: () => `${data.value?.deal.name ?? 'Negócio'} | CRM` })

const details = computed(() => {
  const deal = data.value?.deal
  if (!deal) return []
  return [
    { label: 'Valor', value: formatMoney(deal.value) },
    { label: 'Status', value: STATUS_LABELS[deal.status] },
    { label: 'Empresa', value: deal.corporation_name },
    { label: 'Pessoa', value: deal.person_name },
    { label: 'Proprietário', value: deal.owner_name },
    { label: 'Criado em', value: new Date(deal.created_at).toLocaleDateString('pt-BR') }
  ]
})

function isReached(stage: Stage): boolean {
  const current = data.value?.pipeline.stages.find(s => s.id === data.value?.deal.stage_id)
  return !!current && stage.position <= current.position
}


const { data: activities, refresh: refreshActivities } = useAsyncData(
  () => `deal-activities-${dealId.value}`,
  async () => {
    if (!company.value) return []
    const page = await api.request<Page<Activity>>(`/companies/${company.value.id}/activities`, {
      query: { deal_id: dealId.value, page_size: 100 }
    })
    return page.results
  },
  { watch: [company], default: () => [] }
)

const activityGroups = computed(() => [
  { label: 'Pendentes', items: activities.value.filter(a => !a.done) },
  { label: 'Concluídas', items: activities.value.filter(a => a.done) }
].filter(group => group.items.length))

const activityOpen = ref(false)
const editing = ref<Activity | null>(null)

function editActivity(activity: Activity | null) {
  editing.value = activity
  activityOpen.value = true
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

async function moveTo(stage: Stage) {
  if (!data.value || !company.value || saving.value || stage.id === data.value.deal.stage_id) return
  saving.value = true
  try {
    data.value.deal = await api.request<Deal>(`/companies/${company.value.id}/deals/${data.value.deal.id}`, {
      method: 'PATCH',
      body: { stage_id: stage.id }
    })
  }
  catch (err) {
    toast.add({ title: 'Não foi possível mover o negócio', description: apiErrorMessage(err), color: 'error' })
  }
  finally {
    saving.value = false
  }
}
</script>
