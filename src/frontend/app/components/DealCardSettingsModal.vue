<!-- Owners/admins pick what the funnel cards and their tooltip show, for the whole company. -->
<template>
  <UModal
    v-model:open="open"
    title="Personalizar cards"
    description="Vale para todos da empresa."
    :ui="{ content: 'max-w-md' }"
  >
    <template #body>
      <UAlert
        v-if="errorMessage"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :description="errorMessage"
        class="mb-4"
        data-testid="deal-card-error"
      />

      <p class="mb-4 text-sm text-muted">
        O título do negócio sempre aparece. Marque o que mais deve aparecer:
      </p>

      <div class="grid gap-6 sm:grid-cols-2">
        <UCheckboxGroup
          v-model="card"
          legend="No card"
          :items="DEAL_CARD_FIELDS"
          data-testid="deal-card-fields"
        />
        <UCheckboxGroup
          v-model="tooltip"
          legend="Ao passar o mouse"
          :items="DEAL_TOOLTIP_FIELDS"
          data-testid="deal-tooltip-fields"
        />
      </div>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          label="Salvar"
          :loading="saving"
          :disabled="saving"
          data-testid="deal-card-save"
          @click="save"
        />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { Company } from '~/composables/useCompany'
import type { DealCardField, DealTooltipField } from '~/utils/dealCard'

const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

const card = ref<DealCardField[]>([])
const tooltip = ref<DealTooltipField[]>([])
const saving = ref(false)
const errorMessage = ref('')

// Every open starts from the saved setting.
watch(open, (isOpen) => {
  if (!isOpen) return
  const layout = company.value?.deal_card ?? DEFAULT_DEAL_CARD
  card.value = [...layout.card]
  tooltip.value = [...layout.tooltip]
  errorMessage.value = ''
}, { immediate: true })

/** Checked fields in the order of the list, which is the order they show in. */
function inListOrder<T extends string>(checked: T[], list: { value: T }[]): T[] {
  return list.map(item => item.value).filter(value => checked.includes(value))
}

async function save() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    company.value = await api.request<Company>(`/companies/${company.value.id}`, {
      method: 'PATCH',
      body: {
        deal_card: {
          card: inListOrder(card.value, DEAL_CARD_FIELDS),
          tooltip: inListOrder(tooltip.value, DEAL_TOOLTIP_FIELDS)
        }
      }
    })
    open.value = false
    toast.add({ title: 'Cards atualizados', color: 'success' })
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>
