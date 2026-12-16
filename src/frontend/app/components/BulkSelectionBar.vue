<!-- What to do with a list's picked rows: clear them, edit them, or delete them (a second click confirms). -->
<template>
  <div class="flex items-center gap-2" data-testid="selection-bar">
    <span class="text-sm font-medium text-highlighted">{{ label }}</span>
    <UButton label="Limpar seleção" color="neutral" variant="ghost" size="sm" data-testid="selection-clear" @click="emit('clear')" />
    <UTooltip :text="count > MAX_BULK ? tooMany : undefined">
      <div class="flex gap-2">
        <UButton
          label="Editar"
          icon="i-lucide-pencil"
          color="neutral"
          variant="outline"
          size="sm"
          :disabled="count > MAX_BULK"
          data-testid="selection-edit"
          @click="emit('edit')"
        />
        <UButton
          :label="confirming ? 'Confirmar exclusão' : 'Excluir'"
          icon="i-lucide-trash-2"
          color="error"
          :variant="confirming ? 'solid' : 'ghost'"
          size="sm"
          :loading="deleting"
          :disabled="count > MAX_BULK"
          data-testid="selection-delete"
          @click="remove"
        />
      </div>
    </UTooltip>
  </div>
</template>

<script setup lang="ts">
const MAX_BULK = 1000 // the bulk APIs' limit

const props = defineProps<{ count: number, label: string, tooMany: string, deleting: boolean }>()
const emit = defineEmits<{ clear: [], edit: [], delete: [] }>()

const confirming = ref(false)
watch(() => props.count, () => { confirming.value = false })
watch(() => props.deleting, (busy) => { if (!busy) confirming.value = false })

function remove() {
  if (confirming.value) emit('delete')
  else confirming.value = true
}
</script>
