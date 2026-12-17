<!-- Editable phones or e-mails of a person/corporation: value, type, primary star and remove.
     Inside a UForm, row errors are named "phones.0" / "emails.0" (see contactRowErrors).
     `compact` is for narrow columns: no label, the value on its own line and type, star and remove below it. -->
<template>
  <UFormField :label="compact ? undefined : LISTS[kind].label" :name="kind">
    <div class="space-y-1.5">
      <div v-for="(row, i) in rows" :key="i" class="flex items-start gap-1" :class="{ 'flex-wrap': compact }" data-testid="contact-row">
        <UFormField :name="`${kind}.${i}`" class="flex-1" :class="{ 'basis-full': compact }">
          <UInput
            v-model="row.value"
            :icon="LISTS[kind].icon"
            :type="kind === 'emails' ? 'email' : 'text'"
            :inputmode="kind === 'phones' ? 'tel' : undefined"
            :aria-label="LISTS[kind].item"
            class="w-full"
          />
        </UFormField>
        <USelect v-model="row.type" :items="LISTS[kind].types" :aria-label="`Tipo do ${LISTS[kind].item.toLowerCase()}`" :class="compact ? 'min-w-0 flex-1' : 'w-48'" />
        <UTooltip :text="row.is_primary ? 'Principal' : 'Tornar principal'">
          <UButton
            :icon="row.is_primary ? 'i-lucide-star' : 'i-lucide-star-off'"
            :color="row.is_primary ? 'warning' : 'neutral'"
            variant="ghost"
            :aria-label="row.is_primary ? 'Principal' : 'Tornar principal'"
            :aria-pressed="row.is_primary"
            data-testid="make-primary"
            @click="rows.forEach((r, j) => (r.is_primary = j === i))"
          />
        </UTooltip>
        <UButton
          icon="i-lucide-trash-2"
          color="neutral"
          variant="ghost"
          :aria-label="`Remover ${LISTS[kind].item.toLowerCase()}`"
          @click="rows.splice(i, 1)"
        />
      </div>
      <UButton
        :label="LISTS[kind].item"
        icon="i-lucide-plus"
        color="neutral"
        variant="link"
        size="xs"
        class="px-0 disabled:opacity-40"
        :data-testid="`add-${kind}`"
        :disabled="rows.some(row => !row.value.trim())"
        @click="rows.push({ value: '', type: LISTS[kind].types[0]!.value, is_primary: !rows.length })"
      />
    </div>
  </UFormField>
</template>

<script setup lang="ts">
import type { ContactRow } from '~/utils/contacts'

defineProps<{ kind: 'phones' | 'emails', compact?: boolean }>()
const rows = defineModel<ContactRow[]>({ required: true })

const typeItems = (labels: Record<string, string>) => Object.entries(labels).map(([value, label]) => ({ value, label }))
const LISTS = {
  phones: { label: 'Telefones', item: 'Telefone', icon: 'i-lucide-phone', types: typeItems(PHONE_TYPE_LABELS) },
  emails: { label: 'E-mails', item: 'E-mail', icon: 'i-lucide-mail', types: typeItems(EMAIL_TYPE_LABELS) }
}
</script>
