<!-- Asks why a deal was lost: one of the company's reasons or a typed one, plus an optional note. -->
<template>
  <UModal v-model:open="open" title="Marcar como perdido">
    <template #body>
      <div class="space-y-4">
        <UFormField label="Motivo da perda" name="reason">
          <USelectMenu
            v-model="reason"
            :items="reasons"
            create-item
            placeholder="Escolha ou digite um motivo"
            class="w-full"
            data-testid="lost-reason"
            @create="(name: string) => { reasons.push(name); reason = name }"
          />
        </UFormField>
        <UFormField label="Observação" name="note">
          <UTextarea v-model="note" :rows="3" autoresize class="w-full" data-testid="lost-note" />
        </UFormField>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton label="Marcar como perdido" color="error" data-testid="lost-confirm" @click="confirm" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
const emit = defineEmits<{ confirm: [{ lost_reason: string, lost_note: string }] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const reasons = ref<string[]>([])
const reason = ref<string>()
const note = ref('')

// Every open starts blank, with the company's current reasons.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  reason.value = undefined
  note.value = ''
  try {
    const list = await api.request<{ id: number, name: string }[]>(`/companies/${company.value.id}/lost-reasons`)
    reasons.value = list.map(r => r.name)
  }
  catch {
    reasons.value = [] // a typed reason still works
  }
})

function confirm() {
  emit('confirm', { lost_reason: reason.value?.trim() ?? '', lost_note: note.value.trim() })
  open.value = false
}
</script>
