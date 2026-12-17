<!-- A collapsible section of a sidebar card: title with actions (filter empty fields, edit all) and Cancelar/Salvar while editing. -->
<template>
  <section :class="bare ? '' : ['px-4 py-3', highlight && 'bg-primary/5']" data-testid="sidebar-section">
    <div v-if="!bare" class="flex items-center justify-between gap-2">
      <h3 class="min-w-0 text-sm font-semibold text-highlighted">
        <button
          type="button"
          class="flex items-center gap-1 text-start"
          :aria-expanded="open"
          data-testid="sidebar-toggle"
          @click="open = !open"
        >
          <UIcon name="i-lucide-chevron-down" class="size-4 shrink-0 text-muted transition-transform" :class="open ? '' : '-rotate-90'" />
          <UIcon v-if="highlight" name="i-lucide-star" class="size-4 shrink-0 text-primary" />
          <span class="truncate">{{ title }}</span>
          <span v-if="count" class="font-normal text-muted">{{ count }}</span>
        </button>
      </h3>
      <div class="flex shrink-0 items-center gap-1">
        <UButton
          v-if="canFilter"
          icon="i-lucide-list-filter"
          color="neutral"
          :variant="showEmpty ? 'soft' : 'ghost'"
          size="xs"
          :aria-pressed="showEmpty"
          :title="showEmpty ? 'Esconder campos vazios' : 'Mostrar campos vazios'"
          :aria-label="showEmpty ? 'Esconder campos vazios' : 'Mostrar campos vazios'"
          data-testid="fields-toggle-empty"
          @click="showEmpty = !showEmpty"
        />
        <UButton
          v-if="canEdit && !editing"
          icon="i-lucide-pencil"
          color="neutral"
          variant="ghost"
          size="xs"
          title="Editar campos"
          aria-label="Editar campos"
          data-testid="fields-edit-all"
          @click="emit('edit')"
        />
        <SectionMenu v-if="sectionKey" :section-key="sectionKey" :title="title" :fields="fields" />
      </div>
    </div>

    <div v-show="bare || open" class="space-y-2" :class="{ 'mt-2': !bare }">
      <UAlert v-if="error" color="error" variant="subtle" icon="i-lucide-circle-alert" :description="error" data-testid="section-error" />
      <slot />
      <div v-if="editing" class="flex justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" data-testid="fields-cancel" @click="emit('cancel')" />
        <UButton label="Salvar" :loading="saving" data-testid="fields-save" @click="emit('save')" />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  title: string
  count?: string
  /** Edit-all is on: shows Cancelar / Salvar and hides the pencil. */
  editing?: boolean
  canEdit?: boolean
  /** The "show empty fields" button. */
  canFilter?: boolean
  /** Star and tinted background. */
  highlight?: boolean
  /** Just the content, with no header or padding: nested in another section. */
  bare?: boolean
  /** Key of this section in the deal page layout: shows the owner/admin ⋯ menu for it. */
  sectionKey?: string
  /** Its fields in default order, for the menu. */
  fields?: { key: string, label: string }[]
  saving?: boolean
  error?: string
}>(), { canEdit: true, canFilter: true, count: '', error: '', sectionKey: '', fields: () => [] })
const emit = defineEmits<{ edit: [], cancel: [], save: [] }>()
const showEmpty = defineModel<boolean>('showEmpty', { default: false })

const open = ref(true)
</script>
