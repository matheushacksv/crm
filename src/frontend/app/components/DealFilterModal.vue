<!-- Creates or edits a custom (saved) funnel filter: a name, who sees it, and "all" / "any" condition blocks. -->
<template>
  <UModal v-model:open="open" :title="filter ? 'Editar filtro' : 'Criar filtro personalizado'" :ui="{ content: 'sm:max-w-4xl' }">
    <template #body>
      <div class="space-y-5">
        <div class="flex flex-wrap gap-3">
          <UFormField label="Nome" class="min-w-56 flex-1">
            <UInput v-model="name" :maxlength="100" class="w-full" data-testid="filter-name" />
          </UFormField>
          <UFormField v-if="isCreator" label="Quem vê">
            <USelect v-model="visibility" :items="VISIBILITY" class="w-44" data-testid="filter-visibility" />
          </UFormField>
        </div>

        <section v-for="block in BLOCKS" :key="block.key" class="space-y-2" :data-testid="`block-${block.key}`">
          <div>
            <h3 class="text-sm font-medium text-highlighted">
              {{ block.title }}
            </h3>
            <p class="text-xs text-muted">
              {{ block.hint }}
            </p>
          </div>
          <FilterConditionRow
            v-for="(_, index) in conditions[block.key]"
            :key="index"
            v-model="conditions[block.key][index]!"
            :options="options"
            @remove="conditions[block.key].splice(index, 1)"
          />
          <UButton
            label="Adicionar condição"
            icon="i-lucide-plus"
            color="neutral"
            variant="ghost"
            size="sm"
            :data-testid="`add-${block.key}`"
            @click="conditions[block.key].push(newCondition())"
          />
        </section>

        <p v-if="errorMessage" class="text-sm text-error" data-testid="filter-error">
          {{ errorMessage }}
        </p>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full gap-2">
        <UButton
          v-if="filter"
          :label="confirmDelete ? 'Confirmar exclusão' : 'Excluir'"
          icon="i-lucide-trash-2"
          color="error"
          :variant="confirmDelete ? 'solid' : 'ghost'"
          :loading="busy === 'delete'"
          :disabled="busy !== null"
          data-testid="filter-delete"
          @click="remove"
        />
        <div class="ms-auto flex gap-2">
          <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
          <UButton label="Salvar" :loading="busy === 'save'" :disabled="busy !== null" data-testid="filter-save" @click="save" />
        </div>
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { ConditionOptions } from './FilterConditionRow.vue'

const props = defineProps<{
  filter: SavedFilter | null // null: a new one
  members: FilterMember[]
  stages: ConditionOptions['stages']
  scope: FilterScope // for a new one; fixed once created
}>()
const open = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ saved: [filter: SavedFilter], deleted: [id: number] }>()

const VISIBILITY = [
  { value: 'private', label: 'Só eu' },
  { value: 'company', label: 'Toda a empresa' }
]
const BLOCKS = [
  { key: 'all', title: 'Todas estas condições', hint: 'O negócio precisa atender a cada uma.' },
  { key: 'any', title: 'E pelo menos uma destas', hint: 'Opcional: basta atender a uma delas.' }
] as const

const api = useApi()
const { company } = useCompany()
const { user } = useAuth()

const name = ref('')
const visibility = ref<SavedFilter['visibility']>('private')
const conditions = ref<DealConditions>({ all: [], any: [] })
const errorMessage = ref('')
const busy = ref<'save' | 'delete' | null>(null)
const confirmDelete = ref(false)
const tags = ref<ConditionOptions['tags']>([])

// Only the creator decides who sees a filter (the backend refuses anyone else).
const isCreator = computed(() => !props.filter || props.filter.owner_id === user.value?.id)
const options = computed<ConditionOptions>(() => ({ members: props.members, stages: props.stages, tags: tags.value }))
const base = () => `/companies/${company.value!.id}`

watch(open, async (isOpen) => {
  if (!isOpen) return
  name.value = props.filter?.name ?? ''
  visibility.value = props.filter?.visibility ?? 'private'
  conditions.value = props.filter ? structuredClone(toRaw(props.filter.conditions)) : { all: [newCondition()], any: [] }
  errorMessage.value = ''
  confirmDelete.value = false
  try {
    tags.value = (await api.request<Page<ConditionOptions['tags'][number]>>(`${base()}/tags`, { query: { page_size: 100 } })).results
  }
  catch {
    tags.value = [] // tag conditions just offer nothing to pick
  }
}, { immediate: true })

function validate(): string {
  if (!name.value.trim()) return 'Dê um nome ao filtro.'
  const rows = [...conditions.value.all, ...conditions.value.any]
  if (!rows.length) return 'Adicione pelo menos uma condição.'
  if (rows.some(isIncomplete)) return 'Preencha o valor de cada condição.'
  return ''
}

async function save() {
  errorMessage.value = validate()
  if (errorMessage.value) return
  busy.value = 'save'
  const body = { name: name.value.trim(), conditions: conditions.value, ...(isCreator.value ? { visibility: visibility.value } : {}) }
  try {
    const saved = props.filter
      ? await api.request<SavedFilter>(`${base()}/filters/${props.filter.id}`, { method: 'PATCH', body })
      : await api.request<SavedFilter>(`${base()}/filters`, { method: 'POST', body: { ...body, scope: props.scope } })
    emit('saved', saved)
    open.value = false
  }
  catch (err) {
    errorMessage.value = apiErrorMessage(err)
  }
  finally {
    busy.value = null
  }
}

async function remove() {
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  busy.value = 'delete'
  try {
    await api.request(`${base()}/filters/${props.filter!.id}`, { method: 'DELETE' })
    emit('deleted', props.filter!.id)
    open.value = false
  }
  catch (err) {
    errorMessage.value = apiErrorMessage(err)
  }
  finally {
    busy.value = null
  }
}
</script>
