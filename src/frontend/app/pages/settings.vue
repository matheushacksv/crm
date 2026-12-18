<template>
  <UDashboardPanel id="settings">
    <template #header>
      <UDashboardNavbar title="Configurações">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
      <UDashboardToolbar>
        <UNavigationMenu :items="sections" highlight class="-mx-1 flex-1" />
      </UDashboardToolbar>
    </template>

    <template #body>
      <NuxtPage />
    </template>
  </UDashboardPanel>
</template>

<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

defineOptions({ name: 'SettingsPage' })

// One tab per settings section; each section is a child page.
const sections: NavigationMenuItem[] = [
  { label: 'Campos personalizados', icon: 'i-lucide-list-plus', to: '/settings/fields' },
  { label: 'Configurações da empresa', icon: 'i-lucide-building', to: '/settings/company' }
]
</script>
