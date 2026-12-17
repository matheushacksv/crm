<!-- The ⋯ menu of a deal page section (owners/admins only): move it, arrange its fields, manage the custom fields. -->
<template>
  <template v-if="sections && canManage">
    <UDropdownMenu :items="items">
      <UButton
        icon="i-lucide-ellipsis"
        color="neutral"
        variant="ghost"
        size="xs"
        title="Mais opções"
        aria-label="Mais opções"
        data-testid="section-menu"
      />
    </UDropdownMenu>
    <DealSidebarFieldsModal v-model:open="fieldsOpen" :section="sectionKey" :title="title" :fields="fields" />
  </template>
</template>

<script setup lang="ts">
const props = defineProps<{
  sectionKey: string
  title: string
  /** The section's fields, in default order. */
  fields: { key: string, label: string }[]
}>()

const sections = inject(DEAL_SECTIONS, null)
const { layout, canManage, save } = useDealSidebar()
const fieldsOpen = ref(false)

const index = computed(() => sections?.value.indexOf(props.sectionKey) ?? -1)

// The saved order is the whole current one, so what is shown now is what stays.
// shortcut: sections absent from this deal (no person, say) lose their saved place; revisit if that annoys.
const move = (delta: -1 | 1) => save({ ...layout.value, sections: moveKey(sections!.value, index.value, delta) })

const items = computed(() => [
  [
    { label: 'Mover para cima', icon: 'i-lucide-arrow-up', disabled: index.value <= 0, onSelect: () => void move(-1) },
    { label: 'Mover para baixo', icon: 'i-lucide-arrow-down', disabled: index.value >= (sections?.value.length ?? 0) - 1, onSelect: () => void move(1) }
  ],
  [
    { label: 'Organizar campos', icon: 'i-lucide-list-ordered', onSelect: () => { fieldsOpen.value = true } },
    { label: 'Gerenciar campos', icon: 'i-lucide-settings', to: '/settings/fields' }
  ]
])
</script>
