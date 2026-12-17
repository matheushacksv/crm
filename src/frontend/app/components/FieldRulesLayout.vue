<!-- Two columns for a deal field: its own inputs (slot), Importante and Obrigatório on the left; the funnels with
     their stages on the right: where the field appears (custom fields) or where it is required (standard ones, only
     while Obrigatório is on). Without `rules`, just the inputs. -->
<template>
  <div :class="rules ? 'grid gap-6 md:grid-cols-2' : undefined">
    <div class="space-y-4">
      <slot />
      <template v-if="rules">
        <USwitch
          v-model="important"
          label="Importante"
          description="Aparece em destaque no topo do negócio."
          data-testid="field-important"
        />
        <USwitch
          :model-value="required"
          label="Obrigatório"
          description="O negócio só entra nas etapas marcadas com o campo preenchido."
          data-testid="field-required"
          @update:model-value="setRequired"
        />
      </template>
    </div>

    <div v-if="rules" class="space-y-4 md:border-l md:border-default md:pl-6" data-testid="field-stages">
      <p class="text-sm font-medium text-highlighted">{{ mode === 'appears' ? 'Etapas em que aparece' : 'Etapas em que é obrigatório' }}</p>
      <p v-if="mode === 'required' && !required" class="text-sm text-muted">Ative "Obrigatório" para escolher as etapas.</p>
      <template v-else>
        <UCheckbox
          :model-value="everyStage"
          label="Todas as etapas"
          :ui="{ label: 'font-medium text-highlighted' }"
          data-testid="stage-all"
          @update:model-value="stages = $event === true ? allStageIds(pipelines) : []"
        />
        <div v-for="pipeline in pipelines" :key="pipeline.id" class="space-y-2">
          <UCheckbox
            :model-value="allOf(pipeline)"
            :label="pipeline.name"
            :ui="{ label: 'font-medium text-highlighted' }"
            data-testid="stage-pipeline"
            @update:model-value="togglePipeline(pipeline, $event === true)"
          />
          <div class="space-y-1 pl-6">
            <UCheckbox
              v-for="stage in pipeline.stages"
              :key="stage.id"
              :model-value="stages.includes(stage.id)"
              :label="stage.name"
              data-testid="stage-option"
              @update:model-value="toggle(stage.id, $event === true)"
            />
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{ pipelines: RulePipeline[], rules?: boolean, mode?: 'appears' | 'required' }>(),
  { rules: true, mode: 'appears' }
)
const important = defineModel<boolean>('important', { required: true })
const stages = defineModel<number[]>('stages', { required: true })
const required = defineModel<boolean>('required', { required: true })

// Standard fields: turning Obrigatório on starts with every stage checked; off clears them.
function setRequired(on: boolean) {
  required.value = on
  if (props.mode === 'required') stages.value = on ? allStageIds(props.pipelines) : []
}

const everyStage = computed(() => {
  const all = allStageIds(props.pipelines)
  const picked = all.filter(id => stages.value.includes(id)).length
  return picked === 0 ? false : picked === all.length ? true : 'indeterminate'
})

const toggle = (id: number, on: boolean) => {
  stages.value = on ? [...stages.value, id] : stages.value.filter(s => s !== id)
}

// Checked when every stage is; "indeterminate" when only some are.
const allOf = (pipeline: RulePipeline) => {
  const picked = pipeline.stages.filter(s => stages.value.includes(s.id)).length
  return picked === 0 ? false : picked === pipeline.stages.length ? true : 'indeterminate'
}

function togglePipeline(pipeline: RulePipeline, on: boolean) {
  const ids = pipeline.stages.map(s => s.id)
  stages.value = [...stages.value.filter(s => !ids.includes(s)), ...(on ? ids : [])]
}
</script>
