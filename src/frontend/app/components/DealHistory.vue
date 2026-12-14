<!-- Deals of a person/corporation, each linking to its page. -->
<template>
  <div>
    <p v-if="!deals.length" class="text-sm text-muted">
      Nenhum negócio ainda.
    </p>
    <template v-else>
      <FilterChips v-model="statuses" label="Situação" :options="statusOptions" class="mb-3" />
      <p v-if="!visible.length" class="text-sm text-muted">
        Nenhum negócio com esses filtros.
      </p>
    </template>
    <ul class="divide-y divide-default">
      <li v-for="deal in visible" :key="deal.id" class="flex items-center gap-3 py-2" data-testid="deal-row">
        <NuxtLink :to="`/deals/${deal.id}`" class="min-w-0 flex-1 truncate text-sm text-highlighted hover:underline">
          {{ deal.name }}
        </NuxtLink>
        <span v-if="deal.owner_name" class="hidden truncate text-xs text-muted sm:inline">
          {{ deal.owner_name }}
        </span>
        <span class="shrink-0 text-sm text-highlighted">{{ formatMoney(deal.value) }}</span>
        <UBadge :label="STATUS[deal.status].label" :color="STATUS[deal.status].color" variant="subtle" size="sm" />
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
export interface HistoryDeal {
  id: number
  name: string
  value: string
  status: 'open' | 'won' | 'lost'
  owner_name: string | null
}

const props = defineProps<{ deals: HistoryDeal[] }>()

const STATUS = {
  open: { label: 'Aberto', color: 'neutral' },
  won: { label: 'Ganho', color: 'success' },
  lost: { label: 'Perdido', color: 'error' }
} as const

const PLURAL = { open: 'Abertos', won: 'Ganhos', lost: 'Perdidos' } as const
type Status = keyof typeof PLURAL

// Every status starts on; clicking one hides or shows its deals.
const statuses = ref<Status[]>(['open', 'won', 'lost'])
const statusOptions = computed(() => (Object.keys(PLURAL) as Status[]).map(value => ({
  value,
  label: PLURAL[value],
  count: props.deals.filter(d => d.status === value).length
})))
const visible = computed(() => props.deals.filter(d => statuses.value.includes(d.status)))
</script>
