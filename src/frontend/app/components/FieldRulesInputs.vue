<!-- The "important" and "required in stages" settings of a deal field. -->
<template>
  <div class="space-y-4">
    <USwitch
      v-model="important"
      label="Importante"
      description="Aparece em destaque no topo do negócio."
      data-testid="field-important"
    />
    <UFormField label="Obrigatório nas etapas" help="O negócio só entra nessas etapas com o campo preenchido.">
      <USelectMenu
        v-model="stages"
        :items="stagePickerItems(pipelines)"
        value-key="value"
        multiple
        placeholder="Nenhuma"
        class="w-full"
        data-testid="field-stages"
      />
    </UFormField>
  </div>
</template>

<script setup lang="ts">
defineProps<{ pipelines: RulePipeline[] }>()
const important = defineModel<boolean>('important', { required: true })
const stages = defineModel<number[]>('stages', { required: true })
</script>
