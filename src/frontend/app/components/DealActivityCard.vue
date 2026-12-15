<!-- One activity of the deal page, as a box: the summary line, plus its details when expanded. -->
<template>
  <li class="rounded-lg border border-default p-3" data-testid="activity-row">
    <div class="flex items-center gap-3">
      <UCheckbox
        :model-value="activity.done"
        :aria-label="activity.done ? 'Reabrir atividade' : 'Concluir atividade'"
        data-testid="activity-done"
        @update:model-value="emit('toggleDone', activity)"
      />
      <UIcon :name="activityIcon(activity.type.icon)" :title="activity.type.name" class="size-4 shrink-0 text-muted" />
      <button
        type="button"
        class="min-w-0 flex-1 truncate text-start text-sm hover:underline"
        :class="activity.done ? 'text-muted line-through' : 'text-highlighted'"
        data-testid="activity-open"
        @click="emit('open', activity)"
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
      <UButton
        :icon="activity.pinned_at ? 'i-lucide-pin-off' : 'i-lucide-pin'"
        :color="activity.pinned_at ? 'primary' : 'neutral'"
        variant="ghost"
        size="xs"
        :aria-label="activity.pinned_at ? 'Desafixar do foco' : 'Fixar no foco'"
        :title="activity.pinned_at ? 'Desafixar do foco' : 'Fixar no foco'"
        data-testid="activity-pin"
        @click="emit('togglePin', activity)"
      />
    </div>

    <dl v-if="expanded && details.length" class="mt-2 space-y-1 ps-14 text-xs" data-testid="activity-details">
      <div v-for="row in details" :key="row.label" class="flex gap-2">
        <dt class="shrink-0 text-muted">
          {{ row.label }}
        </dt>
        <dd class="min-w-0 break-words whitespace-pre-line text-default">
          {{ row.value }}
        </dd>
      </div>
    </dl>
  </li>
</template>

<script setup lang="ts">
import type { Activity } from '~/utils/activities'

const props = defineProps<{ activity: Activity, expanded: boolean }>()
const emit = defineEmits<{ open: [Activity], toggleDone: [Activity], togglePin: [Activity] }>()

const details = computed(() => {
  const a = props.activity
  return [
    { label: 'Duração', value: a.duration ? `${a.duration} min` : '' },
    { label: 'Local', value: a.location },
    { label: 'Participantes', value: a.participants.map(p => p.name).join(', ') },
    { label: 'Nota', value: a.note }
  ].filter(row => row.value)
})
</script>
