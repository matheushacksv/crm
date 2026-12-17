<!-- Read-only phones or e-mails as tel:/mailto: links with their type. -->
<template>
  <span v-for="item in items" :key="item.value" class="block break-all">
    <a :href="`${kind === 'phones' ? 'tel' : 'mailto'}:${item.value}`" class="hover:underline">{{ kind === 'phones' ? formatPhone(item.value) : item.value }}</a>
    <span class="ms-1 text-xs text-muted">{{ labels[item.type] ?? item.type }}</span>
  </span>
</template>

<script setup lang="ts">
import type { Email, Phone } from './ContactPicker.vue'

const props = defineProps<{ kind: 'phones' | 'emails', phones?: Phone[], emails?: Email[] }>()

const labels = props.kind === 'phones' ? PHONE_TYPE_LABELS : EMAIL_TYPE_LABELS
const items = computed(() => props.kind === 'phones'
  ? (props.phones ?? []).map(p => ({ value: p.number, type: p.type }))
  : (props.emails ?? []).map(e => ({ value: e.email, type: e.type })))
</script>
