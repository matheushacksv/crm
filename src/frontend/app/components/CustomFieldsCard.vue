<!-- Custom field values of a record (person, corporation): a card of sections, the ungrouped fields (titled `title`) then one per group. -->
<template>
  <UCard :ui="{ body: 'p-0 sm:p-0' }">
    <div class="divide-y divide-default">
      <CustomFieldsSections v-bind="props" @saved="emit('saved')" />
    </div>
  </UCard>
</template>

<script setup lang="ts">
import type { CustomField, FieldGroup } from '~/utils/customFields'

const props = withDefaults(defineProps<{
  title?: string
  fields: CustomField[]
  groups: FieldGroup[]
  values: Record<string, unknown>
  /** URL of the record, PATCHed with `{custom_fields}`. */
  endpoint: string
}>(), { title: 'Detalhes' })
const emit = defineEmits<{ saved: [] }>()
</script>
