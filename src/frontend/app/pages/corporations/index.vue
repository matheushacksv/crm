<template>
  <UDashboardPanel id="corporations">
    <template #header>
      <UDashboardNavbar title="Empresas">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
      <UDashboardToolbar>
        <UInput
          v-model="search"
          icon="i-lucide-search"
          placeholder="Buscar por nome, CNPJ, cidade, telefone ou e-mail"
          aria-label="Buscar empresas"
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
          empty="Nenhuma empresa encontrada."
          data-testid="corporations-table"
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

interface Corporation {
  id: number
  name: string
  city: string
  state: string
  owner_name: string | null
  phones: { number: string, is_primary: boolean }[]
  emails: { email: string, is_primary: boolean }[]
  people_count: number
  open_deals_count: number
}

defineOptions({ name: 'CorporationsPage' })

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
  'corporations',
  async () => {
    if (!company.value) return null
    return api.request<Page<Corporation>>(`/companies/${company.value.id}/corporations`, {
      query: { search: term.value || undefined, page: page.value, page_size: PAGE_SIZE }
    })
  },
  { watch: [company, term, page] }
)

const columns: TableColumn<Corporation>[] = [
  {
    accessorKey: 'name',
    header: 'Nome',
    cell: ({ row }) => h(NuxtLink, { to: `/corporations/${row.original.id}`, class: 'text-highlighted hover:underline' }, () => row.original.name)
  },
  {
    id: 'city',
    header: 'Cidade',
    cell: ({ row }) => [row.original.city, row.original.state].filter(Boolean).join('/') || '—'
  },
  {
    id: 'phone',
    header: 'Telefone',
    cell: ({ row }) => {
      const phone = primaryContact(row.original.phones)
      return phone ? formatPhone(phone.number) : '—'
    }
  },
  { id: 'email', header: 'E-mail', cell: ({ row }) => primaryContact(row.original.emails)?.email ?? '—' },
  { accessorKey: 'owner_name', header: 'Responsável', cell: ({ row }) => row.original.owner_name ?? '—' },
  { accessorKey: 'people_count', header: 'Pessoas' },
  { accessorKey: 'open_deals_count', header: 'Negócios abertos' }
]
</script>
