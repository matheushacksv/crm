<!-- Toggle buttons for a multi-choice filter: each pressed option is kept. -->
<template>
  <div class="flex flex-wrap gap-1" role="group" :aria-label="label">
    <UButton
      v-for="option in options"
      :key="option.value"
      size="xs"
      :color="model.includes(option.value) ? 'primary' : 'neutral'"
      :variant="model.includes(option.value) ? 'soft' : 'ghost'"
      :aria-pressed="model.includes(option.value)"
      data-testid="filter-chip"
      @click="toggle(option.value)"
    >
      {{ option.label }}
      <span class="text-muted">{{ option.count }}</span>
    </UButton>
  </div>
</template>

<script setup lang="ts" generic="T extends string">
defineProps<{ label: string, options: { value: T, label: string, count: number }[] }>()
const model = defineModel<T[]>({ required: true })

function toggle(value: T) {
  model.value = model.value.includes(value) ? model.value.filter(v => v !== value) : [...model.value, value]
}
</script>
