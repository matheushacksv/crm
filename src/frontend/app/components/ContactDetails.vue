<!-- Under a picked person/corporation: its current phones and e-mails, plus inputs to add new
     ones. The new values are saved with the deal (see DealCreateModal). -->
<template>
  <div v-if="contact" class="mt-1.5 space-y-1.5">
    <p
      v-for="line in existing"
      :key="line.text"
      class="flex items-center gap-1.5 text-xs text-muted"
      data-testid="contact-existing"
    >
      <UIcon :name="line.icon" class="size-3.5 shrink-0" />
      <span class="truncate">{{ line.text }}</span>
    </p>

    <div v-for="(_, i) in phones" :key="`phone-${i}`" class="flex items-start gap-1">
      <UFormField :name="`${name}.phones.${i}`" class="flex-1">
        <UInput
          v-model="phones[i]"
          icon="i-lucide-phone"
          placeholder="Telefone"
          inputmode="tel"
          size="sm"
          class="w-full"
          :aria-label="`Novo telefone de ${contact.name}`"
          @beforeinput="blockNonPhoneChars"
        />
      </UFormField>
      <UButton
        icon="i-lucide-x"
        color="neutral"
        variant="ghost"
        size="sm"
        aria-label="Remover telefone"
        @click="phones.splice(i, 1)"
      />
    </div>

    <div v-for="(_, i) in emails" :key="`email-${i}`" class="flex items-start gap-1">
      <UFormField :name="`${name}.emails.${i}`" class="flex-1">
        <UInput
          v-model="emails[i]"
          icon="i-lucide-mail"
          placeholder="E-mail"
          type="email"
          size="sm"
          class="w-full"
          :aria-label="`Novo e-mail de ${contact.name}`"
        />
      </UFormField>
      <UButton
        icon="i-lucide-x"
        color="neutral"
        variant="ghost"
        size="sm"
        aria-label="Remover e-mail"
        @click="emails.splice(i, 1)"
      />
    </div>

    <div class="flex gap-3">
      <UButton
        label="Telefone"
        icon="i-lucide-plus"
        color="neutral"
        variant="link"
        size="xs"
        class="px-0 disabled:opacity-40"
        data-testid="add-phone"
        :disabled="hasBlank(phones)"
        @click="phones.push('')"
      />
      <UButton
        label="E-mail"
        icon="i-lucide-plus"
        color="neutral"
        variant="link"
        size="xs"
        class="px-0 disabled:opacity-40"
        data-testid="add-email"
        :disabled="hasBlank(emails)"
        @click="emails.push('')"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { ContactPick } from './ContactPicker.vue'

// `name` prefixes the form field names, e.g. "personExtra" -> "personExtra.phones.0".
const props = defineProps<{ contact?: ContactPick, name: string }>()
const phones = defineModel<string[]>('phones', { required: true })
const emails = defineModel<string[]>('emails', { required: true })

// Typed or dropped characters that can't be in a phone number never reach the field; pastes are
// checked by the form validation instead.
function blockNonPhoneChars(event: InputEvent) {
  if (event.data && !PHONE_CHARS.test(event.data)) event.preventDefault()
}

// Another input opens only after the previous one is filled.
const hasBlank = (values: string[]) => values.some(v => !v.trim())

const existing = computed(() => [
  ...(props.contact?.phones ?? []).map(p => ({ icon: 'i-lucide-phone', text: formatPhone(p.number) })),
  ...(props.contact?.emails ?? []).map(e => ({ icon: 'i-lucide-mail', text: e.email }))
])
</script>
