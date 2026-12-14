<template>
  <UDashboardPanel id="people">
    <template #header>
      <UDashboardNavbar title="Pessoas">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
      <UDashboardToolbar>
        <UInput
          v-model="search"
          icon="i-lucide-search"
          placeholder="Buscar por nome, CPF, telefone ou e-mail"
          aria-label="Buscar pessoas"
          class="w-full max-w-sm"
        />
      </UDashboardToolbar>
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

      <template v-else>
        <UTable
          :data="data?.results ?? []"
          :columns="columns"
          :loading="status === 'pending'"
          empty="Nenhuma pessoa encontrada."
          data-testid="people-table"
        />
        <div v-if="(data?.count ?? 0) > PAGE_SIZE" class="flex justify-end">
          <UPagination v-model:page="page" :total="data!.count" :items-per-page="PAGE_SIZE" />
        </div>
      </template>
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import { NuxtLink } from '#components'

interface Contact {
  is_primary: boolean
}

interface Person {
  id: number
  name: string
  corporation_name: string | null
  owner_name: string | null
  phones: (Contact & { number: string })[]
  emails: (Contact & { email: string })[]
  open_deals_count: number
}

defineOptions({ name: 'PeoplePage' })

const PAGE_SIZE = 20

const api = useApi()
const { company } = useCompany()

const search = ref('')
const term = ref('') // the search, debounced
const page = ref(1)

let timer: ReturnType<typeof setTimeout> | undefined
watch(search, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    term.value = value.trim()
    page.value = 1
  }, 300)
})
onBeforeUnmount(() => clearTimeout(timer))

const { data, status, error } = await useAsyncData(
  'people',
  async () => {
    if (!company.value) return null
    return api.request<Page<Person>>(`/companies/${company.value.id}/people`, {
      query: { search: term.value || undefined, page: page.value, page_size: PAGE_SIZE }
    })
  },
  { watch: [company, term, page] }
)

function primary<T extends Contact>(items: T[]): T | undefined {
  return items.find(item => item.is_primary) ?? items[0]
}

const columns: TableColumn<Person>[] = [
  {
    accessorKey: 'name',
    header: 'Nome',
    cell: ({ row }) => h(NuxtLink, { to: `/people/${row.original.id}`, class: 'text-highlighted hover:underline' }, () => row.original.name)
  },
  { accessorKey: 'corporation_name', header: 'Empresa', cell: ({ row }) => row.original.corporation_name ?? '—' },
  {
    id: 'phone',
    header: 'Telefone',
    cell: ({ row }) => {
      const phone = primary(row.original.phones)
      return phone ? formatPhone(phone.number) : '—'
    }
  },
  { id: 'email', header: 'E-mail', cell: ({ row }) => primary(row.original.emails)?.email ?? '—' },
  { accessorKey: 'owner_name', header: 'Responsável', cell: ({ row }) => row.original.owner_name ?? '—' },
  { accessorKey: 'open_deals_count', header: 'Negócios abertos' }
]
</script>
