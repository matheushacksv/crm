<!-- The deal's next-activity chevron on a funnel card: yellow none, red overdue, green today,
     gray later. Hovering it lists up to 3 open activities, the most overdue first. -->
<template>
  <UPopover
    v-model:open="open"
    mode="hover"
    :open-delay="OPEN_DELAY"
    :close-delay="200"
    :content="{ side: 'bottom', align: 'end' }"
    :ui="{ content: 'w-72 p-3' }"
  >
    <button
      type="button"
      class="flex size-5 items-center justify-center rounded-full hover:bg-elevated"
      :class="STATUS_CLASSES[status]"
      :aria-label="STATUS_LABELS[status]"
      :title="STATUS_LABELS[status]"
      :data-status="status"
      data-testid="deal-activity-icon"
      @click.prevent.stop
    >
      <UIcon name="i-lucide-circle-chevron-right" class="size-4" aria-hidden="true" />
    </button>

    <template #content>
      <div data-testid="deal-activity-list">
        <p class="mb-2 text-xs font-medium text-muted">
          Próximas atividades
        </p>
        <USkeleton v-if="loading" class="h-12 w-full" />
        <p v-else-if="errorMessage" class="text-sm text-error">
          {{ errorMessage }}
        </p>
        <p v-else-if="!activities.length" class="text-sm text-muted">
          Nenhuma atividade agendada.
        </p>
        <ul v-else class="space-y-2">
          <li v-for="activity in activities" :key="activity.id" class="flex items-center gap-2 text-sm">
            <UIcon :name="activityIcon(activity.type.icon)" :title="activity.type.name" class="size-4 shrink-0 text-muted" />
            <span class="min-w-0 flex-1 truncate text-highlighted">{{ activity.subject }}</span>
            <span class="shrink-0 text-xs" :class="DUE_CLASSES[dueStatus(activity.due_date, activity.due_time)]">
              {{ formatDue(activity.due_date, activity.due_time) }}
            </span>
          </li>
        </ul>
        <UButton
          :to="`/deals/${deal.id}`"
          label="Ver no negócio"
          variant="link"
          size="xs"
          class="mt-2 px-0"
        />
      </div>
    </template>
  </UPopover>
</template>

<script setup lang="ts">
import type { Activity } from '~/utils/activities'
import type { BoardDeal } from '~/utils/dealCard'

type Status = 'none' | DueStatus

const props = defineProps<{ deal: BoardDeal }>()
const emit = defineEmits<{ open: [] }>()

// Shorter than the deal summary's, so resting on the icon shows the activities instead.
const OPEN_DELAY = 150

const STATUS_CLASSES: Record<Status, string> = { none: 'text-warning', ...DUE_CLASSES }
const STATUS_LABELS: Record<Status, string> = {
  none: 'Sem atividade agendada',
  overdue: 'Atividade atrasada',
  today: 'Atividade para hoje',
  later: 'Próxima atividade agendada'
}

const api = useApi()
const { company } = useCompany()

const status = computed<Status>(() => props.deal.next_activity_date
  ? dueStatus(props.deal.next_activity_date, props.deal.next_activity_time)
  : 'none')

const open = ref(false)
const loading = ref(false)
const errorMessage = ref('')
const activities = ref<Activity[]>([])

// Loaded on every open, so a change made elsewhere shows up.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  emit('open')
  loading.value = true
  errorMessage.value = ''
  try {
    const page = await api.request<Page<Activity>>(`/companies/${company.value.id}/activities`, {
      query: { deal_id: props.deal.id, done: false, ordering: 'due', page_size: 3 }
    })
    activities.value = page.results
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    loading.value = false
  }
})
</script>
