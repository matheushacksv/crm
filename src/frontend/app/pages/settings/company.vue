<template>
  <div class="space-y-6">
    <UNavigationMenu :items="sections" highlight class="-mx-1" />
    <NuxtPage />
  </div>
</template>

<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

defineOptions({ name: 'SettingsCompanyPage' })

// One sub-tab per company setting; each is a child page.
const sections: NavigationMenuItem[] = [
  { label: 'Motivos de perda', to: '/settings/company/lost-reasons' }
]
</script>
