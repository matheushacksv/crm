<!-- Two columns for a deal field: its own inputs (slot), Importante and Obrigatório on the left;
     the funnels with the stages where it is required on the right. Without `rules`, just the inputs. -->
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
      <p class="text-sm font-medium text-highlighted">Etapas em que é obrigatório</p>
      <p v-if="!required" class="text-sm text-muted">Ative "Obrigatório" para escolher as etapas.</p>
      <template v-else>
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
withDefaults(defineProps<{ pipelines: RulePipeline[], rules?: boolean }>(), { rules: true })
const important = defineModel<boolean>('important', { required: true })
const stages = defineModel<number[]>('stages', { required: true })
const required = defineModel<boolean>('required', { required: true })

function setRequired(on: boolean) {
  required.value = on
  if (!on) stages.value = []
}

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
