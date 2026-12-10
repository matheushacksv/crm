<template>
  <div>
    <header class="border-b border-default bg-default">
      <div class="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-3">
        <span class="text-lg font-semibold">CRM</span>
        <div class="flex items-center gap-3">
          <div class="text-right text-sm leading-tight">
            <p class="font-medium">
              {{ user?.name || user?.email }}
            </p>
            <p v-if="user?.name" class="text-muted">
              {{ user.email }}
            </p>
          </div>
          <UButton
            label="Sair"
            color="neutral"
            variant="outline"
            icon="i-lucide-log-out"
            :loading="loggingOut"
            @click="onLogout"
          />
        </div>
      </div>
    </header>

    <main class="mx-auto max-w-4xl space-y-4 px-4 py-8">
      <h1 class="text-xl font-semibold">
        Suas empresas
      </h1>

      <UAlert
        v-if="error"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :description="apiErrorMessage(error)"
      />

      <USkeleton v-else-if="status === 'pending'" class="h-24 w-full" />

      <UCard v-else-if="!companies.length">
        <p class="text-center text-muted">
          Você ainda não participa de nenhuma empresa.
        </p>
      </UCard>

      <ul v-else class="divide-y divide-default rounded-lg border border-default bg-default">
        <li
          v-for="company in companies"
          :key="company.id"
          class="flex items-center justify-between gap-4 px-4 py-3"
        >
          <span class="font-medium">{{ company.name }}</span>
          <UBadge :label="roleLabel(company.role)" color="neutral" variant="subtle" />
        </li>
      </ul>
    </main>
  </div>
</template>

<script setup lang="ts">
interface Company {
  id: string
  name: string
  role: 'owner' | 'admin' | 'member'
}

interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

const ROLE_LABELS: Record<Company['role'], string> = {
  owner: 'Proprietário',
  admin: 'Administrador',
  member: 'Membro'
}

useHead({ title: 'Início | CRM' })

const { user, logout } = useAuth()
const api = useApi()

const { data, status, error } = await useAsyncData('companies', () => api.request<Page<Company>>('/companies'))
const companies = computed(() => data.value?.results ?? [])

const loggingOut = ref(false)

function roleLabel(role: Company['role']): string {
  return ROLE_LABELS[role] ?? role
}

async function onLogout() {
  loggingOut.value = true
  try {
    await logout()
    await navigateTo('/login')
  }
  finally {
    loggingOut.value = false
  }
}
</script>
