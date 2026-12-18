<!-- The "Negócio" section of the deal page: value, person, corporation, owner and tags (editable), plus stage, status and creation date (read-only). -->
<template>
  <SidebarSection
    v-model:show-empty="showEmpty"
    title="Negócio"
    :section-key="keys ? undefined : 'deal'"
    :fields="ROWS"
    :bare="!!keys"
    :editing="mode === 'all'"
    :saving="saving"
    :error="error"
    @edit="startEdit('all')"
    @cancel="mode = null"
    @save="saveAll"
  >
    <dl>
      <template v-for="row in shownRows" :key="row.key">
      <SidebarRow
        :label="row.label"
        :icon="keys ? undefined : row.icon"
        :stacked="row.key === 'tags'"
        :editing="row.editable && mode === 'all'"
        :editing-one="mode === row.key"
        :saving="saving"
        :required-for="requiredKeys?.some(k => k === row.key) ? requiredFor : undefined"
        :editable="row.editable"
        @edit="startEdit(row.key)"
        @save="saveOne(row.key)"
        @cancel="mode = null"
      >
        <template v-if="row.key === 'value'">
          {{ formatMoney(deal.value) }}
        </template>
        <NuxtLink v-else-if="row.key === 'person'" :to="`/people/${deal.person_id}`" class="text-primary hover:underline">
          {{ deal.person_name }}
        </NuxtLink>
        <NuxtLink v-else-if="row.key === 'corporation'" :to="`/corporations/${deal.corporation_id}`" class="text-primary hover:underline">
          {{ deal.corporation_name }}
        </NuxtLink>
        <template v-else-if="row.key === 'owner'">
          {{ deal.owner_name }}
        </template>
        <template v-else-if="row.key === 'stage'">
          {{ pipelineName }} · {{ stageName }}
        </template>
        <template v-else-if="row.key === 'status'">
          {{ STATUS_LABELS[deal.status] }}
        </template>
        <template v-else-if="row.key === 'created_at'">
          {{ formatDate(deal.created_at) }}
        </template>
        <TagChips v-else :tags="deal.tags" />

        <template #editor>
          <UInput
            v-if="row.key === 'value'"
            v-model="draft.value"
            inputmode="decimal"
            placeholder="0,00"
            aria-label="Valor"
            autofocus
            class="w-full"
            :color="valueInvalid ? 'error' : undefined"
          />
          <template v-else-if="row.key === 'person' || row.key === 'corporation'">
            <div class="flex gap-1">
              <ContactPicker
                v-model="draft[row.key]"
                :resource="row.key === 'person' ? 'people' : 'corporations'"
                :placeholder="row.key === 'person' ? 'Buscar ou criar pessoa' : 'Buscar ou criar empresa'"
              />
              <UButton
                v-if="row.key === 'corporation' && draft.corporation && draft.person"
                icon="i-lucide-x"
                color="neutral"
                variant="ghost"
                aria-label="Remover empresa"
                data-testid="clear-corporation"
                @click="draft.corporation = undefined"
              />
            </div>
          </template>
          <MemberSelect v-else-if="row.key === 'owner'" v-model="draft.owner_id" />
          <TagSelect v-else v-model="draft.tag_ids" entity="deal" />
          <p v-if="row.key === 'value' && valueInvalid" class="mt-1 text-xs text-error">
            Informe um valor válido, ex.: 2.500,75.
          </p>
        </template>
      </SidebarRow>
      <template v-if="row.key === 'status' && deal.status === 'lost'">
        <SidebarRow v-if="deal.lost_reason" label="Motivo da perda" :icon="keys ? undefined : 'i-lucide-circle-x'">
          {{ deal.lost_reason }}<template v-if="deal.lost_reason_detail"> · {{ deal.lost_reason_detail }}</template>
        </SidebarRow>
        <SidebarRow v-if="deal.lost_note" label="Observação da perda" :icon="keys ? undefined : 'i-lucide-message-square'">
          {{ deal.lost_note }}
        </SidebarRow>
      </template>
      </template>
    </dl>
  </SidebarSection>
</template>

<script setup lang="ts">
import type { ContactPick } from './ContactPicker.vue'
import type { StandardKey } from '~/utils/customFields'

type Key = 'value' | 'person' | 'corporation' | 'owner' | 'tags' | 'stage' | 'status' | 'created_at'

interface Deal {
  id: number
  value: string
  status: 'open' | 'won' | 'lost'
  lost_reason: string
  lost_reason_detail: string
  lost_note: string
  person_id: number | null
  person_name: string | null
  corporation_id: number | null
  corporation_name: string | null
  owner_id: number | null
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
  created_at: string
}

const STATUS_LABELS = { open: 'Aberto', won: 'Ganho', lost: 'Perdido' }
// The last three are read-only.
const ROWS: { key: Key, label: string, icon: string, editable: boolean }[] = [
  { key: 'value', label: 'Valor', icon: 'i-lucide-banknote', editable: true },
  { key: 'person', label: 'Pessoa', icon: 'i-lucide-user', editable: true },
  { key: 'corporation', label: 'Empresa', icon: 'i-lucide-building-2', editable: true },
  { key: 'owner', label: 'Responsável', icon: 'i-lucide-user-check', editable: true },
  { key: 'tags', label: 'Etiquetas', icon: 'i-lucide-tag', editable: true },
  { key: 'stage', label: 'Etapa', icon: 'i-lucide-flag', editable: false },
  { key: 'status', label: 'Status', icon: 'i-lucide-circle-dot', editable: false },
  { key: 'created_at', label: 'Criado em', icon: 'i-lucide-calendar-plus', editable: false }
]

const props = defineProps<{
  deal: Deal
  pipelineName: string
  stageName: string
  /** Opens the Valor editor when mounted (the funnel links here as `?edit=value`). */
  editValue?: boolean
  /** Embedded in another section (Destaque): just these rows, empty ones too, without the read-only ones. */
  keys?: StandardKey[]
  /** The `keys` marked as required to enter the stage named `requiredFor`. */
  requiredKeys?: StandardKey[]
  requiredFor?: string
}>()
const emit = defineEmits<{ saved: [] }>()

const api = useApi()
const { company } = useCompany()
const { layout } = useDealSidebar()

const showEmpty = ref(false)
// 'all' edits every editable row; a key edits just that row.
const mode = ref<'all' | Key | null>(null)
const saving = ref(false)
const error = ref('')

function pick(id: number | null, name: string | null): ContactPick | undefined {
  return id ? { id, name: name ?? '', phones: [], emails: [] } : undefined
}

function draftFrom(deal: Deal) {
  return {
    value: formatMoney(deal.value).replace(/R\$\s*/, ''),
    person: pick(deal.person_id, deal.person_name),
    corporation: pick(deal.corporation_id, deal.corporation_name),
    owner_id: deal.owner_id,
    tag_ids: deal.tags.map(t => t.id)
  }
}

const draft = reactive(draftFrom(props.deal))
const valueInvalid = computed(() => parseMoney(draft.value) === null)

const filled: Record<Key, () => boolean> = {
  value: () => Number(props.deal.value) !== 0,
  person: () => !!props.deal.person_id,
  corporation: () => !!props.deal.corporation_id,
  owner: () => !!props.deal.owner_id,
  tags: () => props.deal.tags.length > 0,
  stage: () => true,
  status: () => true,
  created_at: () => true
}
// Embedded (Destaque): just its rows, as is. Otherwise the layout's order and hidden rows apply.
const shownRows = computed(() => props.keys
  ? ROWS.filter(r => props.keys!.includes(r.key as StandardKey))
  : arrangeRows(ROWS, layout.value, 'deal').filter(r => mode.value === 'all' || showEmpty.value || mode.value === r.key || filled[r.key]()))

function startEdit(next: 'all' | Key) {
  Object.assign(draft, draftFrom(props.deal))
  error.value = ''
  mode.value = next
}

onMounted(() => {
  if (props.editValue) startEdit('value')
})

/** The pick's id, creating the record first when it's new; kept on the pick so a retry doesn't repeat it. */
async function contactId(contact: ContactPick | undefined, resource: 'people' | 'corporations'): Promise<number | null> {
  if (!contact) return null
  if (contact.id === null) {
    const created = await api.request<ContactPick>(`/companies/${company.value!.id}/${resource}`, {
      method: 'POST',
      body: { name: contact.name }
    })
    contact.id = created.id
  }
  return contact.id
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

/** Sends only what changed in the given rows. */
async function save(keys: Key[]) {
  if (saving.value || !company.value) return
  if (keys.includes('value') && valueInvalid.value) return
  saving.value = true
  error.value = ''
  try {
    const body: Record<string, unknown> = {}
    const saved = draftFrom(props.deal)
    if (keys.includes('value') && draft.value !== saved.value) body.value = parseMoney(draft.value)
    if (keys.includes('person') && draft.person?.id !== saved.person?.id) body.person_id = await contactId(draft.person, 'people')
    if (keys.includes('corporation') && draft.corporation?.id !== saved.corporation?.id) body.corporation_id = await contactId(draft.corporation, 'corporations')
    if (keys.includes('owner') && draft.owner_id !== saved.owner_id) body.owner_id = draft.owner_id
    if (keys.includes('tags') && !same(draft.tag_ids, saved.tag_ids)) body.tag_ids = draft.tag_ids
    if (Object.keys(body).length) {
      await api.request(`/companies/${company.value.id}/deals/${props.deal.id}`, { method: 'PATCH', body })
    }
    mode.value = null
    if (Object.keys(body).length) emit('saved')
  }
  catch (e) {
    error.value = apiErrorMessage(e)
  }
  finally {
    saving.value = false
  }
}

const saveAll = () => save(ROWS.filter(r => r.editable).map(r => r.key))
const saveOne = (key: Key) => save([key])
</script>
