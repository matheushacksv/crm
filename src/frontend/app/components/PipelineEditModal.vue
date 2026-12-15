<!-- Edits a pipeline: its name and stages (name, days until a deal stagnates), plus duplicate and delete. -->
<template>
  <UModal v-model:open="open" title="Editar funil" :ui="{ content: 'sm:max-w-xl' }">
    <template #body>
      <div class="space-y-4">
        <UFormField label="Nome do funil" name="name">
          <UInput v-model="name" :maxlength="100" class="w-full" data-testid="pipeline-name" />
        </UFormField>

        <div>
          <div class="mb-1 grid grid-cols-[1fr_9rem_2rem] gap-2 text-xs font-medium text-muted">
            <span>Etapa</span>
            <span>Estagnação (dias)</span>
          </div>
          <ul class="space-y-2">
            <li v-for="row in shownRows" :key="row.key" data-testid="stage-row">
              <div
                v-if="row.deleted"
                class="flex flex-wrap items-center gap-2 rounded-md bg-elevated p-2 text-sm"
                data-testid="stage-move"
              >
                <span class="text-muted line-through">{{ row.name }}</span>
                <span>Mover {{ row.dealCount === 1 ? 'o 1 negócio' : `os ${row.dealCount} negócios` }} para</span>
                <USelect v-model="row.moveTo" :items="moveTargets(row)" size="sm" class="w-44" data-testid="stage-move-to" />
                <UButton label="Desfazer" variant="link" size="sm" @click="row.deleted = false" />
              </div>
              <div v-else class="grid grid-cols-[1fr_9rem_2rem] items-center gap-2">
                <UInput v-model="row.name" :maxlength="100" aria-label="Nome da etapa" data-testid="stage-name" />
                <UInput
                  v-model="row.rotting"
                  type="number"
                  min="1"
                  placeholder="Nunca"
                  aria-label="Dias até estagnar"
                  data-testid="stage-rotting"
                />
                <UButton
                  icon="i-lucide-trash-2"
                  color="neutral"
                  variant="ghost"
                  :disabled="aliveRows.length === 1"
                  :aria-label="`Excluir etapa ${row.name}`"
                  data-testid="stage-delete"
                  @click="removeStage(row)"
                />
              </div>
            </li>
          </ul>
          <UButton
            label="Adicionar etapa"
            icon="i-lucide-plus"
            color="neutral"
            variant="ghost"
            size="sm"
            class="mt-2"
            data-testid="stage-new"
            @click="addStage"
          />
        </div>

        <p v-if="errorMessage" class="text-sm text-error" data-testid="pipeline-error">
          {{ errorMessage }}
        </p>
      </div>
    </template>

    <template #footer>
      <div class="flex w-full flex-wrap items-center gap-2">
        <UButton
          label="Duplicar"
          icon="i-lucide-copy"
          color="neutral"
          variant="ghost"
          :loading="busy === 'duplicate'"
          :disabled="busy !== null"
          data-testid="pipeline-duplicate"
          @click="duplicate"
        />
        <UTooltip :text="canDelete ? undefined : 'A empresa precisa de pelo menos um funil.'">
          <UButton
            :label="confirmDelete ? 'Confirmar exclusão' : 'Excluir funil'"
            icon="i-lucide-trash-2"
            color="error"
            :variant="confirmDelete ? 'solid' : 'ghost'"
            :loading="busy === 'delete'"
            :disabled="!canDelete || busy !== null"
            data-testid="pipeline-delete"
            @click="remove"
          />
        </UTooltip>
        <div class="ms-auto flex gap-2">
          <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
          <UButton
            label="Salvar"
            :loading="busy === 'save'"
            :disabled="busy !== null"
            data-testid="pipeline-save"
            @click="save"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
export interface EditStage {
  id: number
  name: string
  position: number
  rotting_days: number | null
}

export interface EditPipeline {
  id: number
  name: string
  stages: EditStage[]
}

interface Row {
  key: string
  id: number | null // null = new, not saved yet
  name: string
  rotting: string
  deleted: boolean
  dealCount: number
  moveTo?: number
}

const props = defineProps<{ pipeline: EditPipeline, canDelete: boolean }>()
const emit = defineEmits<{ saved: [], duplicated: [id: number], deleted: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { company } = useCompany()

const name = ref('')
const rows = ref<Row[]>([])
const errorMessage = ref('')
const busy = ref<'save' | 'duplicate' | 'delete' | null>(null)
const confirmDelete = ref(false)

const aliveRows = computed(() => rows.value.filter(r => !r.deleted))
// Deleted rows without deals just disappear; with deals they stay to pick where the deals go.
const shownRows = computed(() => rows.value.filter(r => !r.deleted || r.dealCount > 0))

function reset() {
  name.value = props.pipeline.name
  rows.value = props.pipeline.stages.map(s => ({
    key: String(s.id),
    id: s.id,
    name: s.name,
    rotting: s.rotting_days?.toString() ?? '',
    deleted: false,
    dealCount: 0
  }))
  errorMessage.value = ''
  confirmDelete.value = false
}

// Every open, and every reload of the pipeline (after a save, or the copy), starts from the saved one.
watch([open, () => props.pipeline], () => open.value && reset(), { immediate: true })

const base = () => `/companies/${company.value!.id}`
const pipelineUrl = () => `${base()}/pipelines/${props.pipeline.id}`

let newKey = 0
function addStage() {
  rows.value.push({ key: `new-${newKey++}`, id: null, name: '', rotting: '', deleted: false, dealCount: 0 })
}

// Only saved stages that stay can receive the deals.
function moveTargets(row: Row) {
  return rows.value
    .filter(r => r !== row && r.id !== null && !r.deleted)
    .map(r => ({ label: r.name, value: r.id! }))
}

async function removeStage(row: Row) {
  if (row.id === null) {
    rows.value = rows.value.filter(r => r !== row)
    return
  }
  try {
    const page = await api.request<Page<unknown>>(`${base()}/deals`, { query: { stage_id: row.id, page_size: 1 } })
    row.dealCount = page.count
    row.deleted = true
    row.moveTo = moveTargets(row)[0]?.value
  }
  catch (err) {
    errorMessage.value = apiErrorMessage(err)
  }
}

function rottingDays(row: Row): number | null {
  // UInput type=number hands back a number once typed in, despite its string model type.
  const value = String(row.rotting).trim()
  return value === '' ? null : Number(value)
}

function validate(): string {
  if (!name.value.trim()) return 'Dê um nome ao funil.'
  if (aliveRows.value.some(r => !r.name.trim())) return 'Dê um nome a cada etapa.'
  if (aliveRows.value.some(r => {
    const days = rottingDays(r)
    return days !== null && (!Number.isInteger(days) || days < 1)
  })) return 'A estagnação deve ser um número inteiro de dias, a partir de 1.'
  const targets = new Set(aliveRows.value.map(r => r.id))
  if (rows.value.some(r => r.deleted && r.dealCount > 0 && !targets.has(r.moveTo ?? null))) {
    return 'Escolha para qual etapa mover os negócios.'
  }
  return ''
}

async function save() {
  errorMessage.value = validate()
  if (errorMessage.value) return
  busy.value = 'save'
  try {
    if (name.value.trim() !== props.pipeline.name) {
      await api.request(pipelineUrl(), { method: 'PATCH', body: { name: name.value.trim() } })
    }
    // New stages first, so deleting the old ones never leaves the pipeline empty.
    for (const row of aliveRows.value.filter(r => r.id === null)) {
      await api.request(`${pipelineUrl()}/stages`, {
        method: 'POST',
        body: { name: row.name.trim(), rotting_days: rottingDays(row) }
      })
    }
    for (const row of aliveRows.value.filter(r => r.id !== null)) {
      const saved = props.pipeline.stages.find(s => s.id === row.id)!
      if (row.name.trim() === saved.name && rottingDays(row) === saved.rotting_days) continue
      await api.request(`${pipelineUrl()}/stages/${row.id}`, {
        method: 'PATCH',
        body: { name: row.name.trim(), rotting_days: rottingDays(row) }
      })
    }
    for (const row of rows.value.filter(r => r.deleted)) {
      await api.request(`${pipelineUrl()}/stages/${row.id}`, {
        method: 'DELETE',
        query: row.dealCount > 0 ? { move_to_stage_id: row.moveTo } : undefined
      })
    }
    open.value = false
  }
  catch (err) {
    toast.add({ title: 'Não foi possível salvar o funil', description: apiErrorMessage(err), color: 'error' })
  }
  finally {
    busy.value = null
    // Even a partial save changed the pipeline: the page reloads it (and this form with it).
    emit('saved')
  }
}

async function duplicate() {
  busy.value = 'duplicate'
  try {
    const copy = await api.request<EditPipeline>(`${pipelineUrl()}/duplicate`, { method: 'POST' })
    emit('duplicated', copy.id)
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
    const page = await api.request<Page<unknown>>(`${base()}/deals`, { query: { pipeline_id: props.pipeline.id, page_size: 1 } })
    if (page.count) {
      errorMessage.value = `Este funil tem ${page.count === 1 ? '1 negócio' : `${page.count} negócios`}. Mova-os para outro funil antes de excluir.`
      confirmDelete.value = false
      return
    }
    await api.request(pipelineUrl(), { method: 'DELETE' })
    open.value = false
    emit('deleted')
  }
  catch (err) {
    errorMessage.value = apiErrorMessage(err)
  }
  finally {
    busy.value = null
  }
}
</script>
