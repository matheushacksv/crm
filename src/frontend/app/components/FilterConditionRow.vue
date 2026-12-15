<!-- One condition of a custom filter: entity → field → operator → value (the value input follows the field and operator). -->
<template>
  <div class="flex items-start gap-2" data-testid="condition-row">
    <div class="flex flex-1 flex-wrap items-start gap-2">
      <USelect
      :model-value="condition.entity"
      :items="FILTER_ENTITIES"
      class="w-28"
      aria-label="Entidade"
      data-testid="condition-entity"
      @update:model-value="condition = newCondition($event as FilterEntity)"
    />
    <USelect
      :model-value="condition.field"
      :items="FILTER_FIELDS[condition.entity]"
      class="w-40"
      aria-label="Campo"
      data-testid="condition-field"
      @update:model-value="setField"
    />
    <USelect
      :model-value="operator.value"
      :items="OPERATORS[field.kind]"
      class="w-40"
      aria-label="Operador"
      data-testid="condition-operator"
      @update:model-value="setOperator"
    />

    <div class="flex min-w-36 flex-1 gap-2" data-testid="condition-value">
      <template v-if="operator.shape === 'days'">
        <UInput
          :model-value="condition.value as number"
          type="number"
          min="1"
          class="w-24"
          aria-label="Dias"
          @update:model-value="setValue(Number($event))"
        />
        <span class="self-center text-sm text-muted">dias</span>
      </template>
      <template v-else-if="operator.shape !== 'none'">
        <USelect
          v-if="items"
          :model-value="condition.value as (string | number | (string | number)[])"
          :items="items"
          :multiple="operator.shape === 'many'"
          placeholder="Escolha"
          class="w-full"
          aria-label="Valor"
          @update:model-value="setValue($event)"
        />
        <template v-else-if="field.kind === 'date'">
          <USelect
            :model-value="condition.value === 'today' ? 'today' : 'date'"
            :items="[{ value: 'today', label: 'Hoje' }, { value: 'date', label: 'Data específica' }]"
            class="w-40"
            aria-label="Quando"
            @update:model-value="setValue($event === 'today' ? 'today' : null)"
          />
          <UInput
            v-if="condition.value !== 'today'"
            :model-value="(condition.value as string) ?? ''"
            type="date"
            class="flex-1"
            aria-label="Data"
            @update:model-value="setValue($event || null)"
          />
        </template>
        <UInput
          v-else
          :model-value="String(condition.value ?? '')"
          :type="field.kind === 'number' ? 'number' : 'text'"
          class="w-full"
          aria-label="Valor"
          @update:model-value="setValue(field.kind === 'number' && String($event).trim() !== '' ? Number($event) : $event)"
        />
      </template>
    </div>
    </div>

    <UButton
      icon="i-lucide-x"
      color="neutral"
      variant="ghost"
      aria-label="Remover condição"
      data-testid="condition-remove"
      @click="emit('remove')"
    />
  </div>
</template>

<script setup lang="ts">
export interface ConditionOptions {
  members: FilterMember[]
  stages: { value: number, label: string }[]
  tags: { id: number, name: string, entity: string }[]
}

const props = defineProps<{ options: ConditionOptions }>()
const condition = defineModel<DealCondition>({ required: true })
const emit = defineEmits<{ remove: [] }>()

const field = computed(() => fieldDef(condition.value))
const operator = computed(() => operatorDef(condition.value))

// Pick lists for the kinds that have one; null means a typed value.
const items = computed(() => {
  switch (field.value.kind) {
    case 'status': return STATUS_ITEMS
    case 'state': return STATE_ITEMS
    case 'stage': return props.options.stages
    case 'member': return [
      { value: 'me', label: '(usuário atual)' },
      ...props.options.members.map(m => ({ value: m.user_id, label: m.name || m.email }))
    ]
    case 'tag': return props.options.tags
      .filter(t => t.entity === condition.value.entity)
      .map(t => ({ value: t.id, label: t.name }))
    default: return null
  }
})

function setField(name: string) {
  const kind = FILTER_FIELDS[condition.value.entity].find(f => f.value === name)!.kind
  const first = OPERATORS[kind][0]!
  condition.value = { entity: condition.value.entity, field: name, operator: first.value, value: emptyValue(first.shape) }
}

// Switching between operators of the same shape ("é" → "não é") keeps the value.
function setOperator(name: string) {
  const next = OPERATORS[field.value.kind].find(o => o.value === name)!
  const value = next.shape === operator.value.shape ? condition.value.value : emptyValue(next.shape)
  condition.value = { ...condition.value, operator: name, value }
}

function setValue(value: unknown) {
  condition.value = { ...condition.value, value }
}
</script>
