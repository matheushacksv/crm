<template>
  <UDashboardPanel id="corporation">
    <template #header>
      <UDashboardNavbar :title="data?.corporation.name ?? 'Empresa'">
        <template #leading>
          <UButton
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            to="/corporations"
            aria-label="Voltar para empresas"
          />
        </template>
        <template #right>
          <UButton
            v-if="data"
            label="Editar"
            icon="i-lucide-pencil"
            color="neutral"
            variant="outline"
            data-testid="edit-corporation"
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
            :tags="data.corporation.tags"
            :rows="details"
            :phones="data.corporation.phones"
            :emails="data.corporation.emails"
            data-testid="corporation-details"
          />

          <CustomFieldsCard
            v-if="data.fields.length"
            :fields="data.fields"
            :groups="data.groups"
            :values="data.corporation.custom_fields"
            :endpoint="`/companies/${company.id}/corporations/${corporationId}`"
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
            <template #people>
              <p v-if="!data.people.length" class="text-sm text-muted">
                Nenhuma pessoa nesta empresa.
              </p>
              <ul class="divide-y divide-default">
                <li v-for="person in data.people" :key="person.id" class="flex items-center gap-3 py-2" data-testid="person-row">
                  <NuxtLink :to="`/people/${person.id}`" class="min-w-0 flex-1 truncate text-sm text-highlighted hover:underline">
                    {{ person.name }}
                  </NuxtLink>
                  <span class="hidden truncate text-xs text-muted sm:inline">
                    {{ primaryContact(person.emails)?.email }}
                  </span>
                  <span class="shrink-0 text-xs text-muted">
                    {{ phoneOf(person) }}
                  </span>
                </li>
              </ul>
            </template>
          </UTabs>
        </UCard>

        <CorporationEditModal v-model:open="editOpen" :corporation="data.corporation" @saved="refresh()" />
      </div>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TabsItem } from '@nuxt/ui'
import type { Email, Phone } from '~/components/ContactPicker.vue'
import type { EditableCorporation } from '~/components/CorporationEditModal.vue'
import type { HistoryDeal } from '~/components/DealHistory.vue'
import type { DetailRow } from '~/components/EntityDetails.vue'
import type { Activity } from '~/utils/activities'
import type { CustomField, FieldGroup } from '~/utils/customFields'

interface Corporation extends EditableCorporation {
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
  created_at: string
  custom_fields: Record<string, unknown>
}

interface PersonRow {
  id: number
  name: string
  phones: Phone[]
  emails: Email[]
}

defineOptions({ name: 'CorporationPage' })

const tabs = [
  { label: 'Atividades', icon: 'i-lucide-calendar-check', slot: 'activities' as const },
  { label: 'Negócios', icon: 'i-lucide-handshake', slot: 'deals' as const },
  { label: 'Pessoas', icon: 'i-lucide-users', slot: 'people' as const }
] satisfies TabsItem[]

const route = useRoute()
const api = useApi()
const { company } = useCompany()

const corporationId = computed(() => String(route.params.id))
const editOpen = ref(false)

const { data, status, error, refresh } = await useAsyncData(
  () => `corporation-${corporationId.value}`,
  async () => {
    if (!company.value) return null
    const base = `/companies/${company.value.id}`
    // shortcut: shows the first 100 of each; add paging when a corporation has more.
    const query = { corporation_id: corporationId.value, page_size: 100 }
    const fieldQuery = { entity: 'corporation', page_size: 100 }
    const [corporation, activities, deals, people, fields, groups] = await Promise.all([
      api.request<Corporation>(`${base}/corporations/${corporationId.value}`),
      api.request<Page<Activity>>(`${base}/activities`, { query }),
      api.request<Page<HistoryDeal>>(`${base}/deals`, { query }),
      api.request<Page<PersonRow>>(`${base}/people`, { query }),
      api.request<Page<CustomField>>(`${base}/custom-fields`, { query: fieldQuery }),
      api.request<Page<FieldGroup>>(`${base}/custom-field-groups`, { query: fieldQuery })
    ])
    return {
      corporation,
      activities: activities.results,
      deals: deals.results,
      people: people.results,
      fields: fields.results,
      groups: groups.results
    }
  },
  { watch: [company] }
)

function phoneOf(person: PersonRow) {
  const phone = primaryContact(person.phones)
  return phone && formatPhone(phone.number)
}

/** "Av. Paulista, 1000 - sala 5 · Bela Vista · São Paulo/SP · 01310-100" */
function address(c: Corporation) {
  const street = [c.street, c.number].filter(Boolean).join(', ') + (c.complement ? ` - ${c.complement}` : '')
  return [street, c.neighborhood, [c.city, c.state].filter(Boolean).join('/'), c.zip_code && formatZip(c.zip_code)]
    .filter(Boolean)
    .join(' · ')
}

const details = computed<DetailRow[]>(() => {
  const c = data.value?.corporation
  if (!c) return []
  return [
    { label: 'CNPJ', value: c.cnpj && formatCnpj(c.cnpj) },
    { label: 'Segmento', value: c.segment },
    { label: 'Site', value: c.website, to: /^https?:\/\//.test(c.website) ? c.website : `https://${c.website}`, external: true },
    { label: 'Responsável', value: c.owner_name },
    { label: 'Endereço', value: address(c) },
    { label: 'Criada em', value: formatDate(c.created_at) }
  ]
})
</script>
