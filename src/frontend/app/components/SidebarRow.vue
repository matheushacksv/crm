<!-- A label/value row of a sidebar section. A hover pencil edits just this row (editing-one, with ✓ / ✕); `editing` shows the editor while the whole section is edited. -->
<template>
  <!-- While editing (or when `stacked`), the label goes on top so the value gets the full (narrow) width. -->
  <div class="group grid gap-x-2 py-1" :class="editing || editingOne || stacked ? 'grid-cols-1 gap-y-1' : 'grid-cols-[6.5rem_minmax(0,1fr)]'" data-testid="field-row">
    <dt class="pt-0.5 text-xs text-muted">
      {{ label }}<span v-if="requiredFor" class="text-error" :title="`Obrigatório para entrar em ${requiredFor}`" data-testid="required-mark"> *</span>
    </dt>
    <dd v-if="editing" class="min-w-0">
      <slot name="editor" />
    </dd>
    <dd v-else-if="editingOne" class="flex items-start gap-1">
      <div class="min-w-0 flex-1">
        <slot name="editor" />
      </div>
      <UButton icon="i-lucide-check" size="xs" :loading="saving" aria-label="Salvar" data-testid="field-save-one" @click="emit('save')" />
      <UButton icon="i-lucide-x" size="xs" color="neutral" variant="ghost" aria-label="Cancelar" data-testid="field-cancel-one" @click="emit('cancel')" />
    </dd>
    <dd v-else class="flex items-start justify-between gap-1 text-sm text-highlighted">
      <span class="min-w-0 whitespace-pre-line break-words"><slot /></span>
      <UButton
        v-if="editable"
        icon="i-lucide-pencil"
        color="neutral"
        variant="ghost"
        size="xs"
        class="shrink-0 opacity-0 focus:opacity-100 group-hover:opacity-100"
        :aria-label="`Editar ${label}`"
        data-testid="field-edit-one"
        @click="emit('edit')"
      />
    </dd>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  label: string
  editable?: boolean
  /** Name of the stage this field is required to enter: marks the label with a red *. */
  requiredFor?: string
  /** Label above the value even when not editing (wide values such as tags). */
  stacked?: boolean
  editing?: boolean
  editingOne?: boolean
  saving?: boolean
}>()
const emit = defineEmits<{ edit: [], save: [], cancel: [] }>()
</script>
