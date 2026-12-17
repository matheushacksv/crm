<!-- Edits the important / required-in-stages settings of a standard deal field. -->
<template>
  <UModal v-model:open="open" :title="field?.name">
    <template #body>
      <div class="space-y-4">
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="standard-error"
        />
        <FieldRulesInputs v-model:important="important" v-model:stages="stages" :pipelines="pipelines" />
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton label="Salvar" :loading="saving" :disabled="saving" data-testid="standard-save" @click="save" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
const props = defineProps<{ field: StandardField | null, rule: StandardRule | undefined, pipelines: RulePipeline[] }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const important = ref(false)
const stages = ref<number[]>([])
const saving = ref(false)
const errorMessage = ref('')

watch(open, (isOpen) => {
  if (!isOpen) return
  important.value = props.rule?.is_important ?? false
  stages.value = [...props.rule?.required_stage_ids ?? []]
  errorMessage.value = ''
}, { immediate: true })

async function save() {
  if (!company.value || !props.field?.key) return
  saving.value = true
  try {
    await api.request(`/companies/${company.value.id}/custom-fields/standard/${props.field.key}`, {
      method: 'PATCH',
      body: { is_important: important.value, required_stage_ids: stages.value }
    })
    open.value = false
    emit('saved')
  } catch (error) {
    errorMessage.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>
