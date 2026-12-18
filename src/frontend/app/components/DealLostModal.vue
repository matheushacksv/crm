<!-- Asks why a deal was lost: one of the company's reasons ("Outro" asks for a typed detail), plus an optional note. -->
<template>
  <UModal v-model:open="open" title="Marcar como perdido">
    <template #body>
      <div class="space-y-4">
        <UFormField label="Motivo da perda" name="reason">
          <USelectMenu
            v-model="reason"
            :items="reasons"
            placeholder="Escolha um motivo"
            class="w-full"
            data-testid="lost-reason"
          />
        </UFormField>
        <UFormField v-if="other" label="Qual o motivo?" name="detail" required>
          <UInput v-model="detail" :maxlength="255" placeholder="Descreva o motivo" class="w-full" data-testid="lost-detail" />
        </UFormField>
        <UFormField label="Observação" name="note">
          <UTextarea v-model="note" :rows="3" autoresize class="w-full" data-testid="lost-note" />
        </UFormField>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton label="Marcar como perdido" color="error" :disabled="other && !detail.trim()" data-testid="lost-confirm" @click="confirm" />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
const emit = defineEmits<{ confirm: [{ lost_reason: string, lost_note: string, lost_reason_detail?: string }] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const { company } = useCompany()

const reasons = ref<string[]>([])
const reason = ref<string>()
const note = ref('')
const detail = ref('')
const other = computed(() => isOtherLostReason(reason.value))

// Every open starts blank, with the company's current reasons.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  reason.value = undefined
  note.value = ''
  detail.value = ''
  try {
    const list = await api.request<{ id: number, name: string }[]>(`/companies/${company.value.id}/lost-reasons`)
    reasons.value = list.map(r => r.name)
  }
  catch {
    reasons.value = [] // the deal can still be lost without a reason
  }
})

function confirm() {
  emit('confirm', {
    lost_reason: reason.value?.trim() ?? '',
    lost_note: note.value.trim(),
    ...(other.value ? { lost_reason_detail: detail.value.trim() } : {})
  })
  open.value = false
}
</script>
