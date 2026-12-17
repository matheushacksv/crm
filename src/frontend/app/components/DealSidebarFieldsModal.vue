<!-- Owners/admins order a deal page section's fields and pick which ones show, for the whole company. -->
<template>
  <UModal
    v-model:open="open"
    :title="`Organizar campos: ${title}`"
    description="Vale para todos da empresa. Campos ocultos não aparecem nesta seção."
    :ui="{ content: 'max-w-md' }"
  >
    <template #body>
      <ul class="divide-y divide-default" data-testid="sidebar-fields">
        <li v-for="(row, index) in rows" :key="row.key" class="flex items-center gap-2 py-2" data-testid="sidebar-field">
          <span class="min-w-0 flex-1 truncate text-sm">{{ row.label }}</span>
          <UCheckbox
            :model-value="!hidden.includes(row.key)"
            label="Mostrar"
            data-testid="sidebar-field-show"
            @update:model-value="toggle(row.key)"
          />
          <UButton
            icon="i-lucide-arrow-up"
            color="neutral"
            variant="ghost"
            size="xs"
            :disabled="index === 0"
            :aria-label="`Subir ${row.label}`"
            data-testid="sidebar-field-up"
            @click="order = moveKey(order, index, -1)"
          />
          <UButton
            icon="i-lucide-arrow-down"
            color="neutral"
            variant="ghost"
            size="xs"
            :disabled="index === rows.length - 1"
            :aria-label="`Descer ${row.label}`"
            data-testid="sidebar-field-down"
            @click="order = moveKey(order, index, 1)"
          />
        </li>
      </ul>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" data-testid="sidebar-fields-cancel" @click="open = false" />
        <UButton label="Salvar" :loading="saving" data-testid="sidebar-fields-save" @click="submit" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
const props = defineProps<{
  /** Key of the section in the layout. */
  section: string
  title: string
  /** Every field of the section, in default order. */
  fields: { key: string, label: string }[]
}>()
const open = defineModel<boolean>('open', { default: false })

const { layout, save } = useDealSidebar()

const order = ref<string[]>([])
const hidden = ref<string[]>([])
const saving = ref(false)

// Every open starts from the saved layout.
watch(open, (isOpen) => {
  if (!isOpen) return
  const saved = layout.value.fields[props.section]
  order.value = applyOrder(props.fields.map(f => f.key), saved?.order ?? [])
  hidden.value = [...saved?.hidden ?? []]
}, { immediate: true })

const rows = computed(() => order.value.map(key => props.fields.find(f => f.key === key)!))

function toggle(key: string) {
  hidden.value = hidden.value.includes(key) ? hidden.value.filter(k => k !== key) : [...hidden.value, key]
}

async function submit() {
  saving.value = true
  const fields = { ...layout.value.fields, [props.section]: { order: order.value, hidden: hidden.value } }
  if (await save({ ...layout.value, fields })) open.value = false
  saving.value = false
}
</script>
