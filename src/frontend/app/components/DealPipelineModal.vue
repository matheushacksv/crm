<!-- Moves a deal to another pipeline or stage: pick the pipeline, then one of its stages. -->
<template>
  <UModal v-model:open="open" title="Mover negócio">
    <template #body>
      <p v-if="errorMessage" class="text-sm text-error">
        {{ errorMessage }}
      </p>
      <div v-else class="space-y-4">
        <UFormField label="Funil" name="pipeline">
          <USelect
            :model-value="pickedPipeline"
            :items="pipelineItems"
            class="w-full"
            data-testid="move-pipeline"
            @update:model-value="pickPipeline"
          />
        </UFormField>
        <UFormField label="Etapa" name="stage">
          <USelect v-model="pickedStage" :items="stageItems" class="w-full" data-testid="move-stage" />
        </UFormField>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton label="Mover" :disabled="!pickedStage" data-testid="move-confirm" @click="confirm" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
export interface MovePipeline {
  id: number
  name: string
  stages: { id: number, name: string, position: number }[]
}

const props = defineProps<{ pipelineId: number, stageId: number }>()
const emit = defineEmits<{ move: [{ pipeline: MovePipeline, stage_id: number }] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const pipelines = ref<MovePipeline[]>([])
const pickedPipeline = ref<number>()
const pickedStage = ref<number>()
const errorMessage = ref('')

const pipelineItems = computed(() => pipelines.value.map(p => ({ label: p.name, value: p.id })))
const stageItems = computed(() => pipelines.value
  .find(p => p.id === pickedPipeline.value)?.stages
  .map(s => ({ label: s.name, value: s.id })) ?? [])

// Every open starts on the deal's current pipeline and stage.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  pickedPipeline.value = props.pipelineId
  pickedStage.value = props.stageId
  errorMessage.value = ''
  try {
    const page = await api.request<Page<MovePipeline>>(`/companies/${company.value.id}/pipelines`, { query: { page_size: 100 } })
    pipelines.value = page.results
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
})

// Another pipeline starts on its first stage.
function pickPipeline(id: number) {
  pickedPipeline.value = id
  pickedStage.value = pipelines.value.find(p => p.id === id)?.stages[0]?.id
}

function confirm() {
  const pipeline = pipelines.value.find(p => p.id === pickedPipeline.value)
  // Picking where the deal already is changes nothing.
  if (pipeline && pickedStage.value && (pipeline.id !== props.pipelineId || pickedStage.value !== props.stageId)) {
    emit('move', { pipeline, stage_id: pickedStage.value })
  }
  open.value = false
}
</script>
