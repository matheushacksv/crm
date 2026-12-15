<!-- The left card of a person/corporation/deal page: tags, labelled rows (optionally links), phones and e-mails (when given). -->
<template>
  <UCard>
    <div class="space-y-4">
      <div v-if="tags.length" class="flex flex-wrap gap-1 text-xs">
        <span
          v-for="tag in tags"
          :key="tag.id"
          class="inline-flex items-center gap-1 rounded-sm bg-elevated px-1.5 py-0.5 text-default"
        >
          <span class="size-2 shrink-0 rounded-full" :style="{ backgroundColor: tag.color }" />
          {{ tag.name }}
        </span>
      </div>

      <dl class="space-y-3">
        <div v-for="row in rows" :key="row.label">
          <dt class="text-xs text-muted">
            {{ row.label }}
          </dt>
          <dd class="text-sm text-highlighted">
            <NuxtLink v-if="row.value && row.to" :to="row.to" :target="row.external ? '_blank' : undefined" class="hover:underline">
              {{ row.value }}
            </NuxtLink>
            <template v-else>
              {{ row.value || '—' }}
            </template>
          </dd>
        </div>

        <div v-if="phones">
          <dt class="text-xs text-muted">
            Telefones
          </dt>
          <dd v-if="!phones.length" class="text-sm text-highlighted">
            —
          </dd>
          <dd v-for="phone in phones" :key="phone.number" class="text-sm">
            <a :href="`tel:${phone.number}`" class="text-highlighted hover:underline">{{ formatPhone(phone.number) }}</a>
            <span class="ms-1 text-xs text-muted">{{ PHONE_TYPE_LABELS[phone.type] ?? phone.type }}</span>
          </dd>
        </div>

        <div v-if="emails">
          <dt class="text-xs text-muted">
            E-mails
          </dt>
          <dd v-if="!emails.length" class="text-sm text-highlighted">
            —
          </dd>
          <dd v-for="email in emails" :key="email.email" class="truncate text-sm">
            <a :href="`mailto:${email.email}`" class="text-highlighted hover:underline">{{ email.email }}</a>
            <span class="ms-1 text-xs text-muted">{{ EMAIL_TYPE_LABELS[email.type] ?? email.type }}</span>
          </dd>
        </div>
      </dl>
    </div>
  </UCard>
</template>

<script setup lang="ts">
import type { Email, Phone } from './ContactPicker.vue'

export interface DetailRow {
  label: string
  value: string | null | undefined
  /** Makes the value a link; `external` opens it in a new tab. */
  to?: string
  external?: boolean
}

defineProps<{
  tags: { id: number, name: string, color: string }[]
  rows: DetailRow[]
  phones?: Phone[]
  emails?: Email[]
}>()
</script>
