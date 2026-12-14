<!-- Schedules an activity in a deal, or edits one (pass `activity`). -->
<template>
  <UModal v-model:open="open" :title="activity ? 'Editar atividade' : 'Agendar atividade'" :ui="{ content: 'max-w-xl' }">
    <template #body>
      <UForm
        id="activity-form"
        :state="state"
        :validate="validate"
        class="space-y-4"
        @submit="onSubmit"
        @keydown.enter="preventEnterSubmit"
      >
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="activity-error"
        />

        <p v-if="activity" class="text-sm text-muted">
          Negócio:
          <NuxtLink
            :to="`/deals/${activity.deal_id}`"
            class="font-medium text-primary hover:underline"
            data-testid="activity-deal"
            @click="open = false"
          >
            {{ activity.deal_name }}
          </NuxtLink>
        </p>

        <UFormField label="Tipo" name="type_id" required>
          <div class="flex flex-wrap gap-1" role="radiogroup" aria-label="Tipo">
            <UTooltip v-for="type in types" :key="type.id" :text="type.name">
              <UButton
                :icon="activityIcon(type.icon)"
                :color="state.type_id === type.id ? 'primary' : 'neutral'"
                :variant="state.type_id === type.id ? 'solid' : 'outline'"
                role="radio"
                :aria-checked="state.type_id === type.id"
                :aria-label="type.name"
                data-testid="activity-type"
                @click="pickType(type)"
              />
            </UTooltip>
          </div>
        </UFormField>

        <UFormField label="Assunto" name="subject" required>
          <UInput v-model="state.subject" placeholder="Ex.: Ligar para apresentar a proposta" class="w-full" />
        </UFormField>

        <div class="grid gap-4 sm:grid-cols-3">
          <UFormField label="Data" name="due_date" required>
            <UInput v-model="state.due_date" type="date" class="w-full" />
          </UFormField>
          <UFormField label="Hora" name="due_time" hint="opcional">
            <UInput v-model="state.due_time" type="time" class="w-full" />
          </UFormField>
          <UFormField label="Duração" name="duration">
            <USelect v-model="state.duration" :items="DURATION_ITEMS" class="w-full" />
          </UFormField>
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Responsável" name="owner_id">
            <USelect v-model="state.owner_id" :items="ownerItems" class="w-full" />
          </UFormField>
          <UFormField label="Prioridade" name="priority">
            <USelect v-model="state.priority" :items="PRIORITY_ITEMS" class="w-full" />
          </UFormField>
        </div>

        <UFormField label="Local" name="location">
          <UInput v-model="state.location" placeholder="Endereço ou link da reunião" class="w-full" />
        </UFormField>

        <UFormField label="Participantes" name="participants" description="Outras pessoas além do contato do negócio.">
          <USelectMenu
            v-model="state.participants"
            v-model:search-term="peopleSearch"
            :items="peopleItems"
            label-key="name"
            by="id"
            multiple
            ignore-filter
            placeholder="Buscar pessoas"
            class="w-full"
          />
        </UFormField>

        <!-- Alarms are personal: only on your own activities. -->
        <template v-if="isMine">
          <UFormField
            v-if="showReminder"
            label="Alarme"
            name="reminder_minutes"
            :hint="state.due_time ? undefined : 'precisa de hora'"
          >
            <USelect
              v-model="state.reminder_minutes"
              :items="REMINDER_ITEMS"
              :disabled="!state.due_time"
              class="w-full"
            />
          </UFormField>
          <UButton
            v-else
            label="Alarme"
            icon="i-lucide-plus"
            color="neutral"
            variant="link"
            size="xs"
            class="px-0"
            data-testid="show-reminder"
            @click="showReminder = true; state.reminder_minutes = DEFAULT_REMINDER"
          />
        </template>

        <UFormField label="Anotações" name="note">
          <UTextarea v-model="state.note" :rows="3" autoresize class="w-full" />
        </UFormField>

        <UCheckbox v-if="activity" v-model="state.done" label="Concluída" />
      </UForm>
    </template>

    <template #footer>
      <div class="flex w-full items-center gap-2">
        <UButton
          v-if="activity"
          label="Excluir"
          icon="i-lucide-trash-2"
          color="error"
          variant="ghost"
          :disabled="saving"
          data-testid="activity-delete"
          @click="onDelete"
        />
        <div class="ms-auto flex gap-2">
          <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
          <UButton
            type="submit"
            form="activity-form"
            label="Salvar"
            :loading="saving"
            :disabled="saving"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'
import type { Activity, ActivityType } from '~/utils/activities'

interface Member {
  user_id: number
  email: string
  name: string | null
}

interface PersonRef {
  id: number
  name: string
}

const props = defineProps<{ dealId: number, dealOwnerId?: number | null, activity?: Activity | null }>()
const emit = defineEmits<{ saved: [activity: Activity], deleted: [id: number] }>()
const open = defineModel<boolean>('open', { default: false })

// USelect can't hold null or '' as an item value: "none" uses 0 / 'none' and is sent as null / ''.
const NONE = 0
const PRIORITY_ITEMS = [
  { value: 'none', label: 'Nenhuma' },
  ...Object.entries(PRIORITY_LABELS).map(([value, label]) => ({ value, label }))
]
const DURATION_ITEMS = [{ value: NONE, label: '—' }, ...DURATION_OPTIONS]
const REMINDER_ITEMS = [{ value: NONE, label: 'Sem alarme' }, ...REMINDER_OPTIONS]
const DEFAULT_REMINDER = 15

const api = useApi()
const toast = useToast()
const reminders = useReminders()
const { user } = useAuth()
const { company } = useCompany()

function stateFrom(activity?: Activity | null) {
  return {
    type_id: activity?.type.id ?? 0,
    subject: activity?.subject ?? '',
    due_date: activity?.due_date ?? isoDate(new Date()),
    due_time: activity?.due_time?.slice(0, 5) ?? '',
    duration: activity?.duration ?? NONE,
    // A new activity goes to whoever owns the deal.
    owner_id: activity ? activity.owner_id ?? undefined : props.dealOwnerId ?? user.value?.id,
    priority: activity?.priority || 'none',
    location: activity?.location ?? '',
    participants: [...(activity?.participants ?? [])] as PersonRef[],
    reminder_minutes: activity?.reminder_minutes ?? NONE,
    note: activity?.note ?? '',
    done: activity?.done ?? false
  }
}

const state = reactive(stateFrom())
const saving = ref(false)
const errorMessage = ref('')
const types = ref<ActivityType[]>([])
const members = ref<Member[]>([])
const peopleSearch = ref('')
const peopleFound = ref<PersonRef[]>([])
const showReminder = ref(false)

const isMine = computed(() => state.owner_id === user.value?.id)
// A new owner starts without the previous owner's alarm (the backend drops it too).
watch(() => state.owner_id, (owner) => {
  if (owner === props.activity?.owner_id) return
  state.reminder_minutes = NONE
  showReminder.value = false
})

const ownerItems = computed(() => members.value.map(m => ({ label: m.name || m.email, value: m.user_id })))
// Picked participants stay listed even when the search doesn't return them.
const peopleItems = computed(() => [
  ...state.participants,
  ...peopleFound.value.filter(p => !state.participants.some(s => s.id === p.id))
])

// Every open starts from the activity (or a blank one for today) and reloads the options.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  Object.assign(state, stateFrom(props.activity))
  showReminder.value = state.reminder_minutes !== NONE
  errorMessage.value = ''
  const base = `/companies/${company.value.id}`
  try {
    const [t, m] = await Promise.all([
      api.request<Page<ActivityType>>(`${base}/activity-types`, { query: { page_size: 100 } }),
      api.request<Page<Member>>(`${base}/members`, { query: { page_size: 100 } })
    ])
    types.value = t.results
    members.value = m.results
    if (!state.type_id) pickType(types.value[0])
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
}, { immediate: true })

let timer: ReturnType<typeof setTimeout> | undefined
watch(peopleSearch, (term) => {
  clearTimeout(timer)
  timer = setTimeout(async () => {
    if (!company.value) return
    try {
      const page = await api.request<Page<PersonRef>>(`/companies/${company.value.id}/people`, {
        query: { search: term.trim() || undefined, page_size: 20 }
      })
      peopleFound.value = page.results.map(({ id, name }) => ({ id, name }))
    }
    catch {
      peopleFound.value = []
    }
  }, 250)
})
onBeforeUnmount(() => clearTimeout(timer))

/** Picking a type also names the activity after it, unless the user typed a subject. */
function pickType(type?: ActivityType) {
  if (!type) return
  const previous = types.value.find(t => t.id === state.type_id)
  if (!state.subject.trim() || state.subject === previous?.name) state.subject = type.name
  state.type_id = type.id
}

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  if (!values.type_id) errors.push({ name: 'type_id', message: 'Escolha o tipo.' })
  if (!values.subject?.trim()) errors.push({ name: 'subject', message: 'Informe o assunto.' })
  if (!values.due_date) errors.push({ name: 'due_date', message: 'Informe a data.' })
  return errors
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  const body = {
    type_id: state.type_id,
    subject: state.subject.trim(),
    due_date: state.due_date,
    due_time: state.due_time || null,
    duration: state.duration || null,
    owner_id: state.owner_id ?? null,
    priority: state.priority === 'none' ? '' : state.priority,
    location: state.location.trim(),
    participant_ids: state.participants.map(p => p.id),
    note: state.note,
    // Someone else's alarm is theirs: left out, the backend keeps it (or drops it with a new owner).
    // A reminder needs a time to ring.
    ...(isMine.value && { reminder_minutes: (state.due_time && state.reminder_minutes) || null })
  }
  if (body.reminder_minutes) askNotificationPermission()
  const url = `/companies/${company.value.id}/activities`
  try {
    const saved = props.activity
      ? await api.request<Activity>(`${url}/${props.activity.id}`, { method: 'PATCH', body: { ...body, done: state.done } })
      : await api.request<Activity>(url, { method: 'POST', body: { ...body, deal_id: props.dealId } })
    open.value = false
    toast.add({ title: props.activity ? 'Atividade atualizada' : 'Atividade agendada', color: 'success' })
    emit('saved', saved)
    void reminders.reload()
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}

async function onDelete() {
  if (!props.activity || !company.value) return
  saving.value = true
  try {
    await api.request(`/companies/${company.value.id}/activities/${props.activity.id}`, { method: 'DELETE' })
    open.value = false
    toast.add({ title: 'Atividade excluída', color: 'success' })
    emit('deleted', props.activity.id)
    void reminders.reload()
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>
