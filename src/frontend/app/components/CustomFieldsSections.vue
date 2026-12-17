<!-- The ungrouped custom fields as one section, then one section per field group (with fields), for a sidebar card. -->
<template>
  <CustomFieldsSection
    v-if="ungrouped.length || (alwaysUngrouped && !fields.length)"
    :title="title"
    :fields="ungrouped"
    :values="values"
    :endpoint="endpoint"
    @saved="emit('saved')"
  />
  <CustomFieldsSection
    v-for="group in sections"
    :key="group.id"
    :title="group.name"
    :fields="group.fields"
    :values="values"
    :endpoint="endpoint"
    counter
    data-testid="fields-group"
    @saved="emit('saved')"
  />
</template>

<script setup lang="ts">
import type { CustomField, FieldGroup } from '~/utils/customFields'

const props = defineProps<{
  /** Title of the ungrouped section. */
  title: string
  fields: CustomField[]
  groups: FieldGroup[]
  values: Record<string, unknown>
  endpoint: string
  /** Shows the ungrouped section, with its "no fields" hint, even when there are no fields at all. */
  alwaysUngrouped?: boolean
}>()
const emit = defineEmits<{ saved: [] }>()

const ungrouped = computed(() => props.fields.filter(f => f.group_id === null))
const sections = computed(() => [...props.groups]
  .sort((a, b) => a.position - b.position)
  .map(group => ({ ...group, fields: props.fields.filter(f => f.group_id === group.id) }))
  .filter(group => group.fields.length))
</script>
