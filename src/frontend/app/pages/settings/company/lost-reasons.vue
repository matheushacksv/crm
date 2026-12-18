<template>
  <section class="max-w-2xl space-y-3">
    <div>
      <h2 class="font-semibold text-highlighted">Motivos de perda</h2>
      <p class="text-sm text-muted">
        Motivos que aparecem ao marcar um negócio como perdido. "Outro" é fixo e pede para digitar o motivo.
      </p>
    </div>

    <UAlert v-if="error" color="error" variant="subtle" :description="error" data-testid="reasons-error" />

    <ul class="divide-y divide-default rounded-lg border border-default" data-testid="reasons">
      <li
        v-for="reason in reasons"
        :key="reason.id"
        class="flex h-12 items-center gap-2 px-3"
        :class="dragId === reason.id ? 'opacity-50' : ''"
        data-testid="reason"
        @dragover.prevent
        @drop.prevent="dropOn(reason)"
      >
        <template v-if="canManage && !reason.is_other">
          <button
            type="button"
            draggable="true"
            class="flex shrink-0 cursor-grab items-center text-muted hover:text-default active:cursor-grabbing"
            :aria-label="`Mover motivo ${reason.name} (setas para cima e para baixo)`"
            data-testid="reason-drag"
            @dragstart="onDragStart($event, reason)"
            @dragend="dragId = null"
            @keydown.up.prevent="shift(reason, -1)"
            @keydown.down.prevent="shift(reason, 1)"
          >
            <UIcon name="i-lucide-grip-vertical" class="size-4" />
          </button>
        </template>
        <!-- Keeps the fixed row's name in line with the draggable ones. -->
        <span v-else-if="canManage" class="size-4 shrink-0" />

        <template v-if="editing === reason.id">
          <UInput
            v-model="draft"
            :maxlength="255"
            size="sm"
            class="min-w-0 flex-1"
            aria-label="Nome do motivo"
            data-testid="reason-input"
            @keydown.enter.prevent="rename(reason)"
            @keydown.esc.prevent="editing = null"
          />
          <UButton icon="i-lucide-check" color="neutral" variant="ghost" size="sm" aria-label="Salvar" :disabled="busy" data-testid="reason-save" @click="rename(reason)" />
          <UButton icon="i-lucide-x" color="neutral" variant="ghost" size="sm" aria-label="Cancelar" data-testid="reason-cancel" @click="editing = null" />
        </template>
        <template v-else>
          <span class="min-w-0 flex-1 truncate" data-testid="reason-name">{{ reason.name }}</span>
          <UBadge v-if="reason.is_other" label="Fixo" icon="i-lucide-lock" color="neutral" variant="subtle" size="sm" title="Fixo: pede para digitar o motivo" data-testid="reason-fixed" />
          <template v-else-if="canManage">
            <UButton icon="i-lucide-pencil" color="neutral" variant="ghost" size="sm" :aria-label="`Renomear motivo ${reason.name}`" :disabled="busy" data-testid="reason-rename" @click="startRename(reason)" />
            <UButton
              icon="i-lucide-trash-2"
              :label="confirmDelete === reason.id ? 'Confirmar exclusão' : undefined"
              color="error"
              :variant="confirmDelete === reason.id ? 'solid' : 'ghost'"
              size="sm"
              :aria-label="`Excluir motivo ${reason.name}`"
              :disabled="busy"
              data-testid="reason-delete"
              @click="remove(reason)"
            />
          </template>
        </template>
      </li>
    </ul>

    <form v-if="canManage" class="flex items-center gap-2" @submit.prevent="add">
      <UInput v-model="newName" :maxlength="255" placeholder="Novo motivo" aria-label="Novo motivo" class="flex-1" data-testid="reason-new" />
      <UButton type="submit" label="Adicionar" icon="i-lucide-plus" :disabled="busy || !newName.trim()" data-testid="reason-add" />
    </form>
  </section>
</template>

<script setup lang="ts">
defineOptions({ name: 'SettingsLostReasonsPage' })

interface LostReason { id: number, name: string, is_other: boolean }

const api = useApi()
const { company } = useCompany()
const canManage = computed(() => company.value?.role === 'owner' || company.value?.role === 'admin')
const base = computed(() => `/companies/${company.value!.id}/lost-reasons`)

const { data, refresh } = await useAsyncData(
  'settings-lost-reasons',
  async () => company.value ? await api.request<LostReason[]>(`/companies/${company.value.id}/lost-reasons`) : [],
  { watch: [company] }
)
// Local copy: moves show at once and are replaced by the server's answer.
const reasons = ref<LostReason[]>([])
watch(data, (value) => { reasons.value = [...(value ?? [])] }, { immediate: true })

const busy = ref(false)
const error = ref('')
const newName = ref('')
const editing = ref<number | null>(null)
const draft = ref('')
const confirmDelete = ref<number | null>(null)
const dragId = ref<number | null>(null)

async function act(run: () => Promise<void>) {
  busy.value = true
  error.value = ''
  try {
    await run()
  } catch (err) {
    error.value = apiErrorMessage(err)
    await refresh()
  } finally {
    busy.value = false
  }
}

const add = () => act(async () => {
  await api.request(base.value, { method: 'POST', body: { name: newName.value.trim() } })
  newName.value = ''
  await refresh()
})

function startRename(reason: LostReason) {
  editing.value = reason.id
  draft.value = reason.name
}

const rename = (reason: LostReason) => act(async () => {
  await api.request(`${base.value}/${reason.id}`, { method: 'PATCH', body: { name: draft.value.trim() } })
  editing.value = null
  await refresh()
})

function remove(reason: LostReason) {
  if (confirmDelete.value !== reason.id) {
    confirmDelete.value = reason.id
    return
  }
  confirmDelete.value = null
  return act(async () => {
    await api.request(`${base.value}/${reason.id}`, { method: 'DELETE' })
    await refresh()
  })
}

// Only the movable reasons are reordered; "Outro" always goes last.
function save(movable: LostReason[]) {
  const other = reasons.value.filter(r => r.is_other)
  const previous = reasons.value
  reasons.value = [...movable, ...other]
  return act(async () => {
    try {
      reasons.value = await api.request<LostReason[]>(`${base.value}/order`, {
        method: 'PUT',
        body: { reason_ids: reasons.value.map(r => r.id) }
      })
    } catch (err) {
      reasons.value = previous
      throw err
    }
  })
}

function onDragStart(event: DragEvent, reason: LostReason) {
  dragId.value = reason.id
  // Firefox only starts a drag when data is set.
  event.dataTransfer?.setData('text/plain', String(reason.id))
}

function dropOn(target: LostReason) {
  const movable = reasons.value.filter(r => !r.is_other)
  const from = movable.findIndex(r => r.id === dragId.value)
  dragId.value = null
  const to = movable.indexOf(target)
  if (from < 0 || to < 0 || from === to) return
  const [moved] = movable.splice(from, 1)
  movable.splice(to, 0, moved!)
  save(movable)
}

function shift(reason: LostReason, step: -1 | 1) {
  const movable = reasons.value.filter(r => !r.is_other)
  const from = movable.indexOf(reason)
  const to = from + step
  if (busy.value || to < 0 || to >= movable.length) return
  movable.splice(from, 1)
  movable.splice(to, 0, reason)
  save(movable)
}
</script>
