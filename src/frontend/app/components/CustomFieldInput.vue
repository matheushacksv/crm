<!-- The input of one custom field. v-model is the stored value; null means empty. -->
<template>
  <UTextarea v-if="field.field_type === 'long_text'" v-model="asText" autoresize :rows="2" class="w-full" />
  <UInput v-else-if="field.field_type === 'text'" v-model="asText" class="w-full" />
  <UInput v-else-if="field.field_type === 'number'" v-model="asNumber" type="number" class="w-full" />
  <UInput v-else-if="field.field_type === 'money'" :model-value="moneyText" inputmode="decimal" placeholder="0,00" class="w-full" @update:model-value="setMoney" />
  <UInput v-else-if="field.field_type === 'date'" v-model="asText" type="date" class="w-full" />
  <USelect v-else-if="field.field_type === 'boolean'" v-model="asBoolean" :items="BOOLEAN_ITEMS" class="w-full" />
  <USelect v-else-if="field.field_type === 'single_option'" v-model="asOption" :items="optionItems" class="w-full" />
  <USelectMenu
    v-else-if="field.field_type === 'multiple_options'"
    v-model="asOptions"
    multiple
    value-key="id"
    label-key="label"
    :items="field.options"
    class="w-full"
  />
  <MemberSelect v-else v-model="asUser" />
</template>

<script setup lang="ts">
import type { CustomField } from '~/utils/customFields'

const props = defineProps<{ field: CustomField }>()
const model = defineModel<unknown>({ required: true })

// USelect can't hold null as an item value: "empty" is a sentinel here.
const BOOLEAN_ITEMS = [{ label: '—', value: 'none' }, { label: 'Sim', value: 'yes' }, { label: 'Não', value: 'no' }]

const asText = computed({
  get: () => (model.value as string | null) ?? '',
  set: (v: string) => (model.value = v || null)
})
const asNumber = computed({
  get: () => (model.value == null ? '' : String(model.value)),
  set: (v: string) => (model.value = v === '' ? null : Number(v))
})
const asBoolean = computed({
  get: () => (model.value === null || model.value === undefined ? 'none' : model.value ? 'yes' : 'no'),
  set: (v: string) => (model.value = v === 'none' ? null : v === 'yes')
})
const optionItems = computed(() => [{ label: '—', value: 0 }, ...props.field.options.map(o => ({ label: o.label, value: o.id }))])
const asOption = computed({
  get: () => (model.value as number | null) ?? 0,
  set: (v: number) => (model.value = v || null)
})
const asOptions = computed({
  get: () => (model.value as number[] | null) ?? [],
  set: (v: number[]) => (model.value = v.length ? v : null)
})
const asUser = computed({
  get: () => model.value as number | null,
  set: (v: number | null) => (model.value = v)
})

// Money keeps what was typed ("1.500,50") and emits the API's decimal string; typos are left for the API to reject.
const moneyText = ref(model.value == null ? '' : String(model.value))
function setMoney(text: string | number | undefined) {
  moneyText.value = String(text ?? '').trim()
  model.value = moneyText.value ? (parseMoney(moneyText.value) ?? moneyText.value) : null
}
</script>
