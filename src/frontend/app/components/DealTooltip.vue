<!-- Hover summary of a funnel card; which lines show is the company's deal card setting. -->
<template>
  <div class="space-y-1.5 text-xs" data-testid="deal-tooltip">
    <NuxtLink
      :to="`/deals/${deal.id}`"
      class="block text-sm font-medium break-words text-highlighted hover:underline"
      data-testid="deal-hover-title"
    >
      {{ deal.name }}
    </NuxtLink>

    <template v-for="field in fields" :key="field">
      <div v-if="field === 'tags' && deal.tags.length" class="flex flex-wrap gap-1">
        <span
          v-for="tag in deal.tags"
          :key="tag.id"
          class="inline-flex items-center gap-1 rounded-sm bg-elevated px-1.5 py-0.5 text-default"
        >
          <span class="size-2 shrink-0 rounded-full" :style="{ backgroundColor: tag.color }" />
          {{ tag.name }}
        </span>
      </div>
      <NuxtLink
        v-else-if="field === 'value'"
        :to="{ path: `/deals/${deal.id}`, query: { edit: 'value' } }"
        class="block text-default hover:underline"
        title="Editar valor"
        data-testid="deal-hover-value"
      >
        {{ formatMoney(deal.value) }}
      </NuxtLink>
      <p v-else-if="field === 'contact' && contacts.length" class="text-muted" data-testid="deal-hover-contact">
        <template v-for="(contact, i) in contacts" :key="contact.to">
          <template v-if="i">
            ·
          </template>
          <NuxtLink :to="contact.to" class="hover:text-highlighted hover:underline">
            {{ contact.name }}
          </NuxtLink>
        </template>
      </p>
      <p v-else-if="field === 'owner' && deal.owner_name" class="flex items-center gap-1 text-muted">
        <UIcon name="i-lucide-user" class="shrink-0" />
        {{ deal.owner_name }}
      </p>
      <p v-else-if="field === 'stage_time'" class="flex items-center gap-1 text-muted">
        <UIcon name="i-lucide-hourglass" class="shrink-0" />
        Nesta etapa {{ timeAgo(deal.stage_changed_at ?? deal.created_at) }}
      </p>
      <p v-else-if="field === 'created_at'" class="text-muted">
        Criado em {{ formatDate(deal.created_at) }}
      </p>
      <p v-else-if="field === 'updated_at'" class="text-muted">
        Atualizado {{ timeAgo(deal.updated_at) }}
      </p>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { BoardDeal, DealTooltipField } from '~/utils/dealCard'

const props = defineProps<{ deal: BoardDeal, fields: DealTooltipField[] }>()

// Corporation first, like the card's contact line; each opens its page.
const contacts = computed(() => [
  props.deal.corporation_id && { to: `/corporations/${props.deal.corporation_id}`, name: props.deal.corporation_name },
  props.deal.person_id && { to: `/people/${props.deal.person_id}`, name: props.deal.person_name }
].filter(contact => !!contact))
</script>
