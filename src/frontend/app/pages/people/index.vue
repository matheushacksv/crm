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
        <BulkSelectionBar
          v-if="pickedCount"
          :count="pickedCount"
          :label="`${pickedCount} ${pickedCount === 1 ? 'pessoa selecionada' : 'pessoas selecionadas'}`"
          too-many="Selecione no máximo 1000 pessoas."
          :deleting="deleting"
          @clear="clearSelection"
          @edit="bulkOpen = true"
          @delete="removePicked"
        />
        <UTable
          :data="people"
          :columns="columns"
          :loading="status === 'pending'"
          empty="Nenhuma pessoa encontrada."
          data-testid="people-table"
          @scroll.passive="onTableScroll"
        />
        <!-- Scrolling the table loads the next page; the button is there for keyboards and tall screens. -->
        <div v-if="hasMore" class="flex justify-center">
          <UButton
            label="Carregar mais"
            color="neutral"
            variant="ghost"
            size="sm"
            :loading="loadingMore"
            data-testid="load-more"
            @click="loadMore"
          />
        </div>
      </template>

      <PersonBulkEditPanel
        v-if="company"
        v-model:open="bulkOpen"
        :count="pickedCount"
        :selection="selection"
        @saved="refresh"
      />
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

const PAGE_SIZE = 50

const api = useApi()
const toast = useToast()
const { company } = useCompany()

const search = ref('')
const term = ref('') // the search, debounced

let timer: ReturnType<typeof setTimeout> | undefined
watch(search, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    term.value = value.trim()
  }, 300)
})
onBeforeUnmount(() => clearTimeout(timer))

function fetchPage(page: number) {
  return api.request<Page<Person>>(`/companies/${company.value!.id}/people`, {
    query: { search: term.value || undefined, page, page_size: PAGE_SIZE }
  })
}

// The first page; scrolling appends the next ones to `people`.
const { data, status, error, refresh } = await useAsyncData(
  'people',
  async () => company.value ? fetchPage(1) : null,
  { watch: [company, term] }
)
const {
  rows: people, hasMore, loadingMore, loadMore, onTableScroll, pickedCount, clearSelection, selection: selectionWith, selectColumn
} = useBulkList({ data, fetchPage, loadError: 'Não foi possível carregar mais pessoas' })
const bulkOpen = ref(false)
const deleting = ref(false)
const selection = computed(() => selectionWith({ search: term.value || undefined }))

async function removePicked() {
  deleting.value = true
  try {
    const { count } = await api.request<{ count: number }>(`/companies/${company.value!.id}/people/bulk-delete`, {
      method: 'POST',
      body: { selection: selection.value }
    })
    toast.add({ title: count === 1 ? '1 pessoa excluída' : `${count} pessoas excluídas`, color: 'success' })
    await refresh()
  } catch (err) {
    toast.add({ title: 'Não foi possível excluir as pessoas', description: apiErrorMessage(err), color: 'error' })
  } finally {
    deleting.value = false
  }
}

const columns: TableColumn<Person>[] = [
  selectColumn,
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
      const phone = primaryContact(row.original.phones)
      return phone ? formatPhone(phone.number) : '—'
    }
  },
  { id: 'email', header: 'E-mail', cell: ({ row }) => primaryContact(row.original.emails)?.email ?? '—' },
  { accessorKey: 'owner_name', header: 'Responsável', cell: ({ row }) => row.original.owner_name ?? '—' },
  { accessorKey: 'open_deals_count', header: 'Negócios abertos' }
]
</script>
