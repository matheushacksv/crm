<!-- Creates or edits a custom field: name, type (fixed once created), its options in order (option types) and, on deals, important / required and the stages where it appears. -->
<template>
  <UModal v-model:open="open" :title="field ? 'Editar campo' : 'Novo campo'" :ui="{ content: entity === 'deal' ? 'sm:max-w-3xl' : undefined }">
    <template #body>
      <FieldRulesLayout
        v-model:important="important"
        v-model:stages="stages"
        v-model:required="required"
        :rules="entity === 'deal'"
        :pipelines="pipelines"
      >
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="field-error"
        />
        <UFormField label="Grupo">
          <USelect v-model="groupId" :items="groupItems" class="w-full" data-testid="field-group" />
        </UFormField>
        <UFormField label="Nome" required>
          <UInput v-model="name" class="w-full" data-testid="field-name" />
        </UFormField>
        <UFormField label="Tipo" :help="field ? 'O tipo não muda depois de criado.' : undefined">
          <USelect v-model="fieldType" :items="FIELD_TYPES" :disabled="!!field" class="w-full" data-testid="field-type" />
        </UFormField>
        <UFormField v-if="hasOptions(fieldType)" label="Opções">
          <div class="space-y-2">
            <div v-for="(option, i) in options" :key="i" class="flex gap-1">
              <UInput v-model="option.label" :aria-label="`Opção ${i + 1}`" class="w-full" data-testid="field-option" />
              <UButton
                icon="i-lucide-x"
                color="neutral"
                variant="ghost"
                :aria-label="`Remover opção ${i + 1}`"
                :disabled="options.length === 1"
                data-testid="field-option-remove"
                @click="options.splice(i, 1)"
              />
            </div>
            <UButton
              label="Adicionar opção"
              icon="i-lucide-plus"
              color="neutral"
              variant="ghost"
              size="sm"
              data-testid="field-option-add"
              @click="options.push({ id: null, label: '' })"
            />
          </div>
        </UFormField>
      </FieldRulesLayout>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton label="Salvar" :loading="saving" :disabled="saving" data-testid="field-save" @click="save" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
const props = defineProps<{ entity: FieldEntity, field: CustomField | null, pipelines: RulePipeline[], groups: FieldGroup[] }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const name = ref('')
const fieldType = ref<FieldType>('text')
const options = ref<{ id: number | null, label: string }[]>([])
const important = ref(false)
const stages = ref<number[]>([])
const required = ref(false)
// USelect can't hold null: 'none' stands for "no group".
const groupId = ref<number | 'none'>('none')
const groupItems = computed(() => [{ label: 'Sem grupo', value: 'none' as const }, ...props.groups.map(g => ({ label: g.name, value: g.id }))])
const saving = ref(false)
const errorMessage = ref('')

// Every open starts from the saved field, or blank.
watch(open, (isOpen) => {
  if (!isOpen) return
  name.value = props.field?.name ?? ''
  fieldType.value = props.field?.field_type ?? 'text'
  options.value = props.field?.options.map(o => ({ id: o.id, label: o.label })) ?? [{ id: null, label: '' }]
  important.value = props.field?.is_important ?? false
  required.value = props.field?.is_required ?? false
  groupId.value = props.field?.group_id ?? 'none'
  stages.value = checkedStages(props.field ?? undefined, props.pipelines)
  errorMessage.value = ''
}, { immediate: true })

const groupOut = () => groupId.value === 'none' ? null : groupId.value

async function save() {
  const labels = options.value.map(o => ({ ...o, label: o.label.trim() })).filter(o => o.label)
  if (!name.value.trim()) errorMessage.value = 'Informe o nome.'
  else if (hasOptions(fieldType.value) && !labels.length) errorMessage.value = 'Informe ao menos uma opção.'
  else if (props.entity === 'deal' && !stages.value.length) errorMessage.value = 'Escolha ao menos uma etapa.'
  else errorMessage.value = ''
  if (errorMessage.value || !company.value) return

  const rules = props.entity === 'deal' ? rulesBody(important.value, required.value, stages.value, props.pipelines) : {}
  saving.value = true
  try {
    const base = `/companies/${company.value.id}/custom-fields`
    if (props.field) {
      await api.request(`${base}/${props.field.id}`, {
        method: 'PATCH',
        body: { name: name.value.trim(), group_id: groupOut(), ...rules, ...(hasOptions(fieldType.value) && { options: labels }) }
      })
    } else {
      await api.request(base, {
        method: 'POST',
        body: {
          entity: props.entity,
          name: name.value.trim(),
          field_type: fieldType.value,
          group_id: groupOut(),
          options: hasOptions(fieldType.value) ? labels.map(o => o.label) : [],
          ...rules
        }
      })
    }
    open.value = false
    emit('saved')
  } catch (error) {
    errorMessage.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>
