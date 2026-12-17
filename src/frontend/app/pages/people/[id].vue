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
        <div class="space-y-4">
          <EntityDetails
            :tags="data.person.tags"
            :rows="details"
            :phones="data.person.phones"
            :emails="data.person.emails"
            data-testid="person-details"
          />

          <CustomFieldsCard
            v-if="data.fields.length"
            :fields="data.fields"
            :groups="data.groups"
            :values="data.person.custom_fields"
            :endpoint="`/companies/${company.id}/people/${personId}`"
            @saved="refresh()"
          />
        </div>

        <UCard>
          <UTabs :items="tabs" variant="link" :ui="{ content: 'pt-2' }">
            <template #activities>
              <ActivityHistory :activities="data.activities" @changed="refresh()" />
            </template>
            <template #deals>
              <DealHistory :deals="data.deals" />
            </template>
          </UTabs>
        </UCard>

        <PersonEditModal v-model:open="editOpen" :person="data.person" @saved="refresh()" />
      </div>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TabsItem } from '@nuxt/ui'
import type { HistoryDeal } from '~/components/DealHistory.vue'
import type { DetailRow } from '~/components/EntityDetails.vue'
import type { EditablePerson } from '~/components/PersonEditModal.vue'
import type { Activity } from '~/utils/activities'
import type { CustomField, FieldGroup } from '~/utils/customFields'

interface Person extends EditablePerson {
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
  created_at: string
  custom_fields: Record<string, unknown>
}

defineOptions({ name: 'PersonPage' })

const tabs = [
  { label: 'Atividades', icon: 'i-lucide-calendar-check', slot: 'activities' as const },
  { label: 'Negócios', icon: 'i-lucide-handshake', slot: 'deals' as const }
] satisfies TabsItem[]

const route = useRoute()
const api = useApi()
const { company } = useCompany()

const personId = computed(() => String(route.params.id))
const editOpen = ref(false)

const { data, status, error, refresh } = await useAsyncData(
  () => `person-${personId.value}`,
  async () => {
    if (!company.value) return null
    const base = `/companies/${company.value.id}`
    // shortcut: shows the first 100 activities and deals; add paging when someone has more.
    const query = { person_id: personId.value, page_size: 100 }
    const fieldQuery = { entity: 'person', page_size: 100 }
    const [person, activities, deals, fields, groups] = await Promise.all([
      api.request<Person>(`${base}/people/${personId.value}`),
      api.request<Page<Activity>>(`${base}/activities`, { query }),
      api.request<Page<HistoryDeal>>(`${base}/deals`, { query }),
      api.request<Page<CustomField>>(`${base}/custom-fields`, { query: fieldQuery }),
      api.request<Page<FieldGroup>>(`${base}/custom-field-groups`, { query: fieldQuery })
    ])
    return { person, activities: activities.results, deals: deals.results, fields: fields.results, groups: groups.results }
  },
  { watch: [company] }
)

const details = computed<DetailRow[]>(() => {
  const person = data.value?.person
  if (!person) return []
  return [
    { label: 'Empresa', value: person.corporation_name, to: `/corporations/${person.corporation_id}` },
    { label: 'Responsável', value: person.owner_name },
    { label: 'CPF', value: person.cpf && formatCpf(person.cpf) },
    { label: 'Criada em', value: formatDate(person.created_at) }
  ]
})
</script>
