<template>
  <UDashboardPanel id="funnel">
    <template #header>
      <UDashboardNavbar :title="pipeline?.name ?? 'Funil'">
        <template #leading>
          <UDashboardSidebarCollapse />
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

      <USkeleton v-else-if="status === 'pending'" class="h-64 w-full" />

      <div v-else class="flex h-full gap-4 overflow-x-auto pb-2">
        <section
          v-for="stage in pipeline?.stages ?? []"
          :key="stage.id"
          class="flex w-72 shrink-0 flex-col rounded-lg bg-elevated/50 p-3"
          data-testid="stage-column"
        >
          <h2 class="text-sm font-semibold text-highlighted">
            {{ stage.name }}
          </h2>
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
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

useHead({ title: 'Funil | CRM' })

const api = useApi()
const { company } = useCompany()

// shortcut: shows the first pipeline only; add a pipeline picker when companies use several.
const { data: pipeline, status, error } = await useAsyncData(
  'funnel-pipeline',
  async () => {
    if (!company.value) return null
    const page = await api.request<Page<Pipeline>>(`/companies/${company.value.id}/pipelines`)
    return page.results[0] ?? null
  },
  { watch: [company] }
)
</script>
