<!-- Switches the deals between the kanban (/) and the list (/deals). -->
<template>
  <UFieldGroup size="sm" data-testid="deal-view-toggle">
    <UTooltip v-for="view in VIEWS" :key="view.to" :text="view.label">
      <UButton
        :to="view.to"
        :icon="view.icon"
        color="neutral"
        :variant="route.path === view.to ? 'solid' : 'outline'"
        :aria-label="view.label"
        :aria-current="route.path === view.to ? 'page' : undefined"
      />
    </UTooltip>
  </UFieldGroup>
</template>

<script setup lang="ts">
const VIEWS = [
  { to: '/', icon: 'i-lucide-kanban', label: 'Kanban' },
  { to: '/deals', icon: 'i-lucide-list', label: 'Lista' }
]

const route = useRoute()
</script>
