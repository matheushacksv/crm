<!-- The funnel's filter picker: favorites, one filter per user, and the built-in and saved ones. -->
<template>
  <div class="flex items-center gap-1">
    <UFieldGroup size="sm">
      <UPopover v-model:open="open" :content="{ align: 'end' }">
        <UButton
          icon="i-lucide-filter"
          trailing-icon="i-lucide-chevron-down"
          :label="active.key === DEFAULT_FILTER ? 'Filtro' : active.label"
          :aria-label="`Filtro: ${active.label}`"
          color="neutral"
          variant="outline"
          size="sm"
          class="max-w-72"
          :class="active.key !== DEFAULT_FILTER && PICKER_ACTIVE"
          :ui="{ label: 'truncate' }"
          data-testid="filter-menu"
        />

        <template #content>
          <div class="flex w-80 flex-col gap-2 p-2">
            <UTabs v-model="tab" :items="tabs" :content="false" size="xs" variant="link" />

            <ul class="max-h-80 overflow-y-auto" data-testid="filter-options">
              <template v-for="section in sections" :key="section.title">
                <li v-if="section.title && section.filters.length" class="px-2 pt-2 pb-1 text-xs font-medium text-muted">
                  {{ section.title }}
                </li>
                <li v-for="filter in section.filters" :key="filter.key" class="group flex items-center gap-1">
                  <button
                    type="button"
                    class="min-w-0 flex-1 rounded-md px-2 py-1.5 text-start text-sm break-words"
                    :class="filter.key === modelValue ? 'bg-primary/10 text-primary' : 'text-default hover:bg-elevated'"
                    data-testid="filter-option"
                    @click="pick(filter.key)"
                  >
                    {{ filter.label }}
                  </button>
                  <UButton
                    v-if="filter.editable"
                    icon="i-lucide-pencil"
                    color="neutral"
                    variant="ghost"
                    size="xs"
                    class="text-dimmed opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                    :aria-label="`Editar ${filter.label}`"
                    data-testid="filter-edit"
                    @click="open = false; emit('edit', Number(filter.key.slice('saved:'.length)))"
                  />
                  <UButton
                    icon="i-lucide-star"
                    color="neutral"
                    variant="ghost"
                    size="xs"
                    :class="favorites.includes(filter.key) ? 'text-warning' : 'text-dimmed opacity-0 group-hover:opacity-100 focus-visible:opacity-100'"
                    :aria-label="favorites.includes(filter.key) ? `Remover ${filter.label} dos favoritos` : `Favoritar ${filter.label}`"
                    :aria-pressed="favorites.includes(filter.key)"
                    data-testid="filter-favorite"
                    @click="emit('toggle-favorite', filter.key)"
                  />
                </li>
              </template>
              <li v-if="!sections.some(s => s.filters.length)" class="px-2 py-3 text-sm text-muted" data-testid="filter-empty">
                {{ tab === 'favorites' ? 'Marque filtros com a estrela para vê-los aqui.' : 'Nada aqui ainda.' }}
              </li>
            </ul>

            <UButton
              label="Criar filtro personalizado"
              icon="i-lucide-plus"
              color="neutral"
              variant="ghost"
              size="sm"
              class="justify-start border-t border-default pt-2"
              data-testid="filter-create"
              @click="open = false; emit('create')"
            />
          </div>
        </template>
      </UPopover>
      <UTooltip :text="active.editable ? 'Editar filtro' : 'Este filtro não pode ser editado'">
        <UButton
          icon="i-lucide-pencil"
          color="neutral"
          variant="outline"
          :disabled="!active.editable"
          aria-label="Editar filtro"
          data-testid="filter-edit-active"
          @click="emit('edit', Number(active.key.slice('saved:'.length)))"
        />
      </UTooltip>
    </UFieldGroup>
    <UTooltip v-if="active.key !== DEFAULT_FILTER" text="Limpar filtro">
      <UButton
        icon="i-lucide-x"
        color="neutral"
        variant="ghost"
        size="sm"
        aria-label="Limpar filtro"
        data-testid="filter-clear"
        @click="modelValue = DEFAULT_FILTER"
      />
    </UTooltip>
  </div>
</template>

<script setup lang="ts">
const props = defineProps<{
  groups: { users: FunnelFilter[], others: FunnelFilter[], saved: FunnelFilter[] }
  favorites: string[]
  active: FunnelFilter
}>()
const modelValue = defineModel<string>({ required: true })
const emit = defineEmits<{ 'toggle-favorite': [key: string], 'create': [], 'edit': [id: number] }>()

const open = ref(false)
const tabs = [
  { label: 'Favoritos', value: 'favorites' },
  { label: 'Usuários', value: 'users' },
  { label: 'Outros', value: 'others' }
]
const tab = ref(props.favorites.length ? 'favorites' : 'others')

const all = computed(() => [...props.groups.others, ...props.groups.users, ...props.groups.saved])

const sections = computed<{ title?: string, filters: FunnelFilter[] }[]>(() => {
  if (tab.value === 'favorites') {
    // In the order they were starred; a favorite that no longer exists is skipped.
    return [{ filters: props.favorites.map(key => all.value.find(f => f.key === key)).filter(f => f !== undefined) }]
  }
  if (tab.value === 'users') return [{ filters: props.groups.users }]
  return [{ filters: props.groups.others }, { title: 'Personalizados', filters: props.groups.saved }]
})

function pick(key: string) {
  modelValue.value = key
  open.value = false
}
</script>
