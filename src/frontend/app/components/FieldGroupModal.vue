<!-- Creates or renames a group of custom fields. -->
<template>
  <UModal v-model:open="open" :title="group ? 'Renomear grupo' : 'Novo grupo'">
    <template #body>
      <div class="space-y-4">
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="group-error"
        />
        <UFormField label="Nome" required>
          <UInput v-model="name" class="w-full" data-testid="group-name" @keydown.enter="save" />
        </UFormField>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton label="Salvar" :loading="saving" :disabled="saving" data-testid="group-save" @click="save" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
const props = defineProps<{ entity: FieldEntity, group: FieldGroup | null }>()
const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const name = ref('')
const saving = ref(false)
const errorMessage = ref('')

watch(open, (isOpen) => {
  if (!isOpen) return
  name.value = props.group?.name ?? ''
  errorMessage.value = ''
}, { immediate: true })

async function save() {
  errorMessage.value = name.value.trim() ? '' : 'Informe o nome.'
  if (errorMessage.value || !company.value) return
  saving.value = true
  try {
    const base = `/companies/${company.value.id}/custom-field-groups`
    await (props.group
      ? api.request(`${base}/${props.group.id}`, { method: 'PATCH', body: { name: name.value.trim() } })
      : api.request(base, { method: 'POST', body: { entity: props.entity, name: name.value.trim() } }))
    open.value = false
    emit('saved')
  } catch (error) {
    errorMessage.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>
