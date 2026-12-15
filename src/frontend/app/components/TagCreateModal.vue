<!-- Creates a tag (name + color) for one entity of the active company. -->
<template>
  <UModal v-model:open="open" title="Nova etiqueta" :ui="{ content: 'max-w-sm' }">
    <template #body>
      <UForm
        id="tag-create-form"
        :state="state"
        :validate="validate"
        class="space-y-4"
        @submit="onSubmit"
        @keydown.enter="preventEnterSubmit"
      >
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="tag-create-error"
        />

        <UFormField label="Nome" name="name" required>
          <UInput v-model="state.name" placeholder="Ex.: Indicação" :maxlength="30" autofocus class="w-full" />
        </UFormField>

        <UFormField label="Cor" name="color">
          <div class="flex flex-wrap gap-2" role="radiogroup" aria-label="Cor">
            <button
              v-for="color in COLORS"
              :key="color.value"
              type="button"
              role="radio"
              :aria-checked="state.color === color.value"
              :aria-label="color.label"
              :title="color.label"
              class="size-7 rounded-full ring-offset-2 ring-offset-(--ui-bg) transition"
              :class="state.color === color.value ? 'ring-2 ring-(--ui-text-highlighted)' : 'hover:scale-110'"
              :style="{ backgroundColor: color.value }"
              @click="state.color = color.value"
            />
          </div>
        </UFormField>
      </UForm>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="tag-create-form"
          label="Criar"
          :loading="saving"
          :disabled="saving"
        />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'

export interface Tag {
  id: number
  name: string
  color: string
}

const COLORS = [
  { label: 'Cinza', value: '#808080' },
  { label: 'Verde', value: '#17b867' },
  { label: 'Verde-escuro', value: '#286136' },
  { label: 'Azul', value: '#3b82f6' },
  { label: 'Roxo', value: '#8b5cf6' },
  { label: 'Amarelo', value: '#eab308' },
  { label: 'Laranja', value: '#f97316' },
  { label: 'Vermelho', value: '#ef4444' }
]

const props = defineProps<{ entity: 'deal' | 'person' | 'corporation', name?: string }>()
const emit = defineEmits<{ created: [tag: Tag] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const state = reactive({ name: '', color: COLORS[0]!.value })
const saving = ref(false)
const errorMessage = ref('')

// Every open starts clean, with the name typed in the tag menu (if any).
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(state, { name: props.name?.trim().slice(0, 30) ?? '', color: COLORS[0]!.value })
  errorMessage.value = ''
}, { immediate: true })

function validate(values: Partial<typeof state>): FormError[] {
  return values.name?.trim() ? [] : [{ name: 'name', message: 'Informe o nome.' }]
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    const tag = await api.request<Tag>(`/companies/${company.value.id}/tags`, {
      method: 'POST',
      body: { name: state.name.trim(), color: state.color, entity: props.entity }
    })
    open.value = false
    emit('created', tag)
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>
