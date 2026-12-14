<!-- Deals of a person/corporation, each linking to its page. -->
<template>
  <div>
    <p v-if="!deals.length" class="text-sm text-muted">
      Nenhum negócio ainda.
    </p>
    <ul class="divide-y divide-default">
      <li v-for="deal in deals" :key="deal.id" class="flex items-center gap-3 py-2" data-testid="deal-row">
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

defineProps<{ deals: HistoryDeal[] }>()

const STATUS = {
  open: { label: 'Aberto', color: 'neutral' },
  won: { label: 'Ganho', color: 'success' },
  lost: { label: 'Perdido', color: 'error' }
} as const
</script>
