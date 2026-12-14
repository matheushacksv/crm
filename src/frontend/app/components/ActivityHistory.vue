<!-- Activities of a person/corporation, pending then done. One opens in its modal, where its deal is a link. -->
<template>
  <div>
    <p v-if="!activities.length" class="text-sm text-muted">
      Nenhuma atividade ainda.
    </p>
    <template v-else>
      <div class="mb-3 flex flex-wrap gap-x-4 gap-y-1">
        <FilterChips v-model="statuses" label="Situação" :options="statusOptions" />
        <FilterChips v-model="dues" label="Data" :options="dueOptions" />
      </div>
      <p v-if="!groups.length" class="text-sm text-muted">
        Nenhuma atividade com esses filtros.
      </p>
    </template>
    <section v-for="group in groups" :key="group.label" class="not-first:mt-4">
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
          <UIcon :name="activityIcon(activity.type.icon)" :title="activity.type.name" class="size-4 shrink-0 text-muted" />
          <button
            type="button"
            class="min-w-0 flex-1 text-start"
            data-testid="activity-open"
            @click="openActivity(activity)"
          >
            <span class="block truncate text-sm hover:underline" :class="activity.done ? 'text-muted line-through' : 'text-highlighted'">
              {{ activity.subject }}
            </span>
            <span class="block truncate text-xs text-muted">
              {{ activity.deal_name }}
            </span>
          </button>
          <span v-if="activity.owner_name" class="hidden truncate text-xs text-muted sm:inline">
            {{ activity.owner_name }}
          </span>
          <span
            class="shrink-0 text-xs"
            :class="activity.done ? 'text-muted' : DUE_CLASSES[dueStatus(activity.due_date, activity.due_time)]"
          >
            {{ formatDue(activity.due_date, activity.due_time) }}
          </span>
        </li>
      </ul>
    </section>

    <!-- Stays mounted after the first open, so it can animate out. -->
    <ActivityModal
      v-if="editing"
      v-model:open="modalOpen"
      :deal-id="editing.deal_id"
      :activity="editing"
      @saved="emit('changed')"
      @deleted="emit('changed')"
    />
  </div>
</template>

<script setup lang="ts">
import type { Activity, DueStatus } from '~/utils/activities'

const props = defineProps<{ activities: Activity[] }>()
const emit = defineEmits<{ changed: [] }>()

const editing = ref<Activity | null>(null)
const modalOpen = ref(false)

function openActivity(activity: Activity) {
  editing.value = activity
  modalOpen.value = true
}

type Status = 'open' | 'done'
const STATUS_LABELS: Record<Status, string> = { open: 'Abertas', done: 'Concluídas' }
const DUE_LABELS: Record<DueStatus, string> = { overdue: 'Atrasadas', today: 'Hoje', later: 'Futuras' }

// Both filters start with every option on; an activity shows when it matches both.
const statuses = ref<Status[]>(['open', 'done'])
const dues = ref<DueStatus[]>(['overdue', 'today', 'later'])

const statusOf = (a: Activity): Status => a.done ? 'done' : 'open'
const dueOf = (a: Activity) => dueStatus(a.due_date, a.due_time)

// Each filter counts within the other one's selection.
const statusOptions = computed(() => (Object.keys(STATUS_LABELS) as Status[]).map(value => ({
  value,
  label: STATUS_LABELS[value],
  count: props.activities.filter(a => statusOf(a) === value && dues.value.includes(dueOf(a))).length
})))
const dueOptions = computed(() => (Object.keys(DUE_LABELS) as DueStatus[]).map(value => ({
  value,
  label: DUE_LABELS[value],
  count: props.activities.filter(a => dueOf(a) === value && statuses.value.includes(statusOf(a))).length
})))

const visible = computed(() => props.activities.filter(a => statuses.value.includes(statusOf(a)) && dues.value.includes(dueOf(a))))

const groups = computed(() => [
  { label: 'Pendentes', items: visible.value.filter(a => !a.done) },
  { label: 'Concluídas', items: visible.value.filter(a => a.done) }
].filter(group => group.items.length))
</script>
