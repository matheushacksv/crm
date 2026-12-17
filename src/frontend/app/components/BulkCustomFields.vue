<!-- Bulk edit of custom field values. v-model holds only the ticked fields (key -> value, null clears). -->
<template>
  <div v-if="fields.length" class="space-y-5">
    <p class="text-sm font-medium">
      Campos personalizados
    </p>
    <div v-for="field in fields" :key="field.id" class="space-y-2">
      <UCheckbox
        :model-value="field.key in model"
        :label="field.name"
        :data-testid="`bulk-on-custom-${field.key}`"
        @update:model-value="toggle(field.key, $event === true)"
      />
      <template v-if="field.key in model">
        <CustomFieldInput :model-value="model[field.key]" :field="field" @update:model-value="model = { ...model, [field.key]: $event }" />
        <p class="text-xs text-muted">
          Deixe vazio para limpar.
        </p>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CustomField, FieldEntity } from '~/utils/customFields'

const props = defineProps<{ entity: FieldEntity }>()
const model = defineModel<Record<string, unknown>>({ required: true })

const api = useApi()
const { company } = useCompany()
const fields = ref<CustomField[]>([])

function toggle(key: string, ticked: boolean) {
  const { [key]: _, ...rest } = model.value
  model.value = ticked ? { ...rest, [key]: null } : rest
}

onMounted(async () => {
  if (!company.value) return
  try {
    const result = await api.request<Page<CustomField>>(`/companies/${company.value.id}/custom-fields`, {
      query: { entity: props.entity, page_size: 100 }
    })
    fields.value = [...result.results].sort((a, b) => a.position - b.position)
  } catch {
    fields.value = [] // the standard fields still work without them
  }
})
</script>
