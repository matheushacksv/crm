<template>
  <UDashboardGroup unit="rem">
    <UDashboardSidebar
      collapsible
      :default-size="16"
      :min-size="14"
      :max-size="20"
      :ui="{ root: 'bg-(--app-sidebar-bg) border-(--app-sidebar-border)', content: 'bg-(--app-sidebar-bg)', footer: 'border-t border-(--app-sidebar-border)' }">
      <template #header="{ collapsed }">
        <div class="flex min-w-0 items-center gap-2.5">
          <!-- Collapsed, the menu is 2rem wide inside: the logo shrinks to fit. -->
          <AppLogo class="shrink-0" :class="collapsed ? 'h-auto w-full' : 'h-5 w-auto'" />
          <USelect
            v-if="!collapsed && companies.length > 1"
            :model-value="company?.id"
            :items="companies"
            value-key="id"
            label-key="name"
            variant="ghost"
            class="min-w-0 flex-1 font-semibold"
            data-testid="company-switcher"
            aria-label="Trocar de empresa"
            @update:model-value="onSwitch"
          />
          <span v-else-if="!collapsed" class="truncate font-semibold text-highlighted">
            {{ company?.name ?? 'CRM' }}
          </span>
        </div>
      </template>

      <template #default="{ collapsed }">
        <UNavigationMenu
          :collapsed="collapsed"
          :items="navItems"
          orientation="vertical"
          :ui="{ link: 'before:rounded-full' }"
        />
      </template>

      <template #footer="{ collapsed }">
        <div class="flex w-full items-center gap-2" :class="collapsed ? 'flex-col' : ''">
          <UUser
            v-if="!collapsed"
            :name="user?.name || user?.email"
            :description="user?.name ? user.email : undefined"
            class="min-w-0 flex-1"
            :ui="{ wrapper: 'min-w-0', name: 'truncate', description: 'truncate' }"
          />
          <UColorModeButton />
          <UButton
            icon="i-lucide-log-out"
            color="neutral"
            variant="ghost"
            aria-label="Sair"
            :loading="loggingOut"
            @click="onLogout"
          />
        </div>
      </template>
    </UDashboardSidebar>

    <slot />
  </UDashboardGroup>
</template>

<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

// The dashboard fills the window and scrolls inside its panels; the page itself never
// scrolls, so overlays such as the dev-only Nuxt DevTools can't add a page scrollbar.
useHead({ bodyAttrs: { class: 'overflow-hidden' } })

const { user, logout } = useAuth()
const { company, companies, switchCompany } = useCompany()

useReminders().start()

const route = useRoute()

// A section stays highlighted on its detail pages (the list and /deals/7 are the funnel's, /people/7 the people's).
// The active item is a solid green pill (brand-700: white text reads on it in both themes).
const ACTIVE = { class: 'text-white hover:text-white before:bg-brand-700 hover:before:bg-brand-700', ui: { linkLeadingIcon: 'text-white group-hover:text-white' } }
const navItem = (item: NavigationMenuItem): NavigationMenuItem => item.active ? { ...item, ...ACTIVE } : item

const navItems = computed<NavigationMenuItem[]>(() => [
  { label: 'Negócios', icon: 'i-lucide-kanban', to: '/', active: route.path === '/' || route.path.startsWith('/deals') },
  { label: 'Pessoas', icon: 'i-lucide-users', to: '/people', active: route.path.startsWith('/people') },
  { label: 'Empresas', icon: 'i-lucide-building-2', to: '/corporations', active: route.path.startsWith('/corporations') },
  // Settings are for those who manage the company.
  ...(company.value?.role === 'owner' || company.value?.role === 'admin'
    ? [{ label: 'Configurações', icon: 'i-lucide-settings', to: '/settings', active: route.path.startsWith('/settings') }]
    : [])
].map(navItem))

// An open deal or person belongs to the old company, so go back to the funnel.
async function onSwitch(id: string) {
  if (id === company.value?.id) return
  switchCompany(id)
  await navigateTo('/')
}

const loggingOut = ref(false)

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
