<template>
  <UDashboardPanel id="person">
    <template #header>
      <UDashboardNavbar :title="data?.person.name ?? 'Pessoa'">
        <template #leading>
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            to="/people"
            aria-label="Voltar para pessoas"
          />
        </template>
        <template #right>
          <UButton
            v-if="data"
            label="Editar"
            icon="i-lucide-pencil"
            color="neutral"
            variant="outline"
            data-testid="edit-person"
            @click="editOpen = true"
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

      <div v-else-if="data" class="grid items-start gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <UCard data-testid="person-details">
          <div class="space-y-4">
            <div v-if="data.person.tags.length" class="flex flex-wrap gap-1 text-xs">
              <span
                v-for="tag in data.person.tags"
                :key="tag.id"
                class="inline-flex items-center gap-1 rounded-sm bg-elevated px-1.5 py-0.5 text-default"
              >
                <span class="size-2 shrink-0 rounded-full" :style="{ backgroundColor: tag.color }" />
                {{ tag.name }}
              </span>
            </div>

            <dl class="space-y-3">
              <div v-for="row in details" :key="row.label">
                <dt class="text-xs text-muted">
                  {{ row.label }}
                </dt>
                <dd class="text-sm text-highlighted">
                  {{ row.value || '—' }}
                </dd>
              </div>

              <div>
                <dt class="text-xs text-muted">
                  Telefones
                </dt>
                <dd v-if="!data.person.phones.length" class="text-sm text-highlighted">
                  —
                </dd>
                <dd v-for="phone in data.person.phones" :key="phone.number" class="text-sm">
                  <a :href="`tel:${phone.number}`" class="text-highlighted hover:underline">{{ formatPhone(phone.number) }}</a>
                  <span class="ms-1 text-xs text-muted">{{ PHONE_TYPE_LABELS[phone.type] ?? phone.type }}</span>
                </dd>
              </div>

              <div>
                <dt class="text-xs text-muted">
                  E-mails
                </dt>
                <dd v-if="!data.person.emails.length" class="text-sm text-highlighted">
                  —
                </dd>
                <dd v-for="email in data.person.emails" :key="email.email" class="truncate text-sm">
                  <a :href="`mailto:${email.email}`" class="text-highlighted hover:underline">{{ email.email }}</a>
                  <span class="ms-1 text-xs text-muted">{{ EMAIL_TYPE_LABELS[email.type] ?? email.type }}</span>
                </dd>
              </div>
            </dl>
          </div>
        </UCard>

        <UCard>
          <UTabs :items="tabs" variant="link" :ui="{ content: 'pt-2' }">
            <template #activities>
              <p v-if="!data.activities.length" class="text-sm text-muted">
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
                    <UIcon :name="activityIcon(activity.type.icon)" :title="activity.type.name" class="size-4 shrink-0 text-muted" />
                    <!-- Opens the activity; its deal is a link inside the modal. -->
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
            </template>

            <template #deals>
              <p v-if="!data.deals.length" class="text-sm text-muted">
                Nenhum negócio ainda.
              </p>
              <ul class="divide-y divide-default">
                <li v-for="deal in data.deals" :key="deal.id" class="flex items-center gap-3 py-2" data-testid="deal-row">
                  <NuxtLink :to="`/deals/${deal.id}`" class="min-w-0 flex-1 truncate text-sm text-highlighted hover:underline">
                    {{ deal.name }}
                  </NuxtLink>
                  <span v-if="deal.owner_name" class="hidden truncate text-xs text-muted sm:inline">
                    {{ deal.owner_name }}
                  </span>
                  <span class="shrink-0 text-sm text-highlighted">{{ formatMoney(deal.value) }}</span>
                  <UBadge :label="STATUS[deal.status].label" :color="STATUS[deal.status].color" variant="subtle" size="sm" />
                </li>
              </ul>
            </template>
          </UTabs>
        </UCard>

        <ActivityModal
          v-if="editing"
          v-model:open="activityOpen"
          :deal-id="editing.deal_id"
          :activity="editing"
          @saved="refresh()"
          @deleted="refresh()"
        />

        <PersonEditModal v-model:open="editOpen" :person="data.person" @saved="refresh()" />
      </div>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TabsItem } from '@nuxt/ui'
import type { EditablePerson } from '~/components/PersonEditModal.vue'
import type { Activity } from '~/utils/activities'

interface Person extends EditablePerson {
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
  created_at: string
}

interface Deal {
  id: number
  name: string
  value: string
  status: 'open' | 'won' | 'lost'
  owner_name: string | null
}

defineOptions({ name: 'PersonPage' })

const STATUS = {
  open: { label: 'Aberto', color: 'neutral' },
  won: { label: 'Ganho', color: 'success' },
  lost: { label: 'Perdido', color: 'error' }
} as const

const tabs = [
  { label: 'Atividades', icon: 'i-lucide-calendar-check', slot: 'activities' as const },
  { label: 'Negócios', icon: 'i-lucide-handshake', slot: 'deals' as const }
] satisfies TabsItem[]

const route = useRoute()
const api = useApi()
const { company } = useCompany()

const personId = computed(() => String(route.params.id))

const editOpen = ref(false)

// The modal stays mounted after the first open, so it can animate out.
const editing = ref<Activity | null>(null)
const activityOpen = ref(false)

function openActivity(activity: Activity) {
  editing.value = activity
  activityOpen.value = true
}

const { data, status, error, refresh } = await useAsyncData(
  () => `person-${personId.value}`,
  async () => {
    if (!company.value) return null
    const base = `/companies/${company.value.id}`
    // shortcut: shows the first 100 activities and deals; add paging when someone has more.
    const query = { person_id: personId.value, page_size: 100 }
    const [person, activities, deals] = await Promise.all([
      api.request<Person>(`${base}/people/${personId.value}`),
      api.request<Page<Activity>>(`${base}/activities`, { query }),
      api.request<Page<Deal>>(`${base}/deals`, { query })
    ])
    return { person, activities: activities.results, deals: deals.results }
  },
  { watch: [company] }
)

const details = computed(() => {
  const person = data.value?.person
  if (!person) return []
  return [
    { label: 'Empresa', value: person.corporation_name },
    { label: 'Responsável', value: person.owner_name },
    { label: 'CPF', value: person.cpf && formatCpf(person.cpf) },
    { label: 'Criada em', value: formatDate(person.created_at) }
  ]
})

const activityGroups = computed(() => {
  const activities = data.value?.activities ?? []
  return [
    { label: 'Pendentes', items: activities.filter(a => !a.done) },
    { label: 'Concluídas', items: activities.filter(a => a.done) }
  ].filter(group => group.items.length)
})
</script>
