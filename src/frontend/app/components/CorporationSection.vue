<!-- The "Empresa" section of the deal page: the linked corporation's own data, edited in place. -->
<template>
  <SidebarSection
    v-model:show-empty="showEmpty"
    title="Empresa"
    section-key="corporation"
    :fields="ROWS"
    :editing="mode === 'all'"
    :saving="saving"
    :error="error"
    @edit="startEdit('all')"
    @cancel="mode = null"
    @save="saveAll"
  >
    <dl>
      <SidebarRow
        v-for="row in visibleRows"
        :key="row.key"
        :label="row.label"
        :icon="row.icon"
        :stacked="row.key === 'tags'"
        :editing="mode === 'all'"
        :editing-one="mode === row.key"
        :saving="saving"
        editable
        @edit="startEdit(row.key)"
        @save="saveOne(row.key)"
        @cancel="mode = null"
      >
        <NuxtLink v-if="row.key === 'name'" :to="`/corporations/${corporation.id}`" class="text-primary hover:underline">
          {{ corporation.name }}
        </NuxtLink>
        <template v-else-if="row.key === 'cnpj'">
          {{ formatCnpj(corporation.cnpj) }}
        </template>
        <a v-else-if="row.key === 'website'" :href="websiteUrl(corporation.website)" target="_blank" rel="noopener" class="text-primary hover:underline">
          {{ corporation.website }}
        </a>
        <template v-else-if="row.key === 'segment'">
          {{ corporation.segment }}
        </template>
        <ContactValues v-else-if="row.key === 'phones' || row.key === 'emails'" :kind="row.key" :phones="corporation.phones" :emails="corporation.emails" />
        <template v-else-if="row.key === 'address'">
          {{ formatAddress(corporation) }}
        </template>
        <template v-else-if="row.key === 'owner'">
          {{ corporation.owner_name }}
        </template>
        <TagChips v-else :tags="corporation.tags" />

        <template #editor>
          <UInput v-if="row.key === 'name'" v-model="draft.name" aria-label="Nome" autofocus class="w-full" />
          <UInput v-else-if="row.key === 'cnpj'" v-model="draft.cnpj" placeholder="00.000.000/0000-00" aria-label="CNPJ" class="w-full" />
          <UInput v-else-if="row.key === 'website'" v-model="draft.website" placeholder="empresa.com.br" aria-label="Site" class="w-full" />
          <UInput v-else-if="row.key === 'segment'" v-model="draft.segment" placeholder="Ex.: Indústria" aria-label="Segmento" class="w-full" />
          <ContactRows v-else-if="row.key === 'phones' || row.key === 'emails'" v-model="draft[row.key]" :kind="row.key" compact />
          <div v-else-if="row.key === 'address'" class="grid grid-cols-2 gap-1.5">
            <UInput v-model="draft.zip_code" placeholder="CEP" inputmode="numeric" aria-label="CEP" />
            <USelect v-model="draft.state" :items="STATE_CHOICES" aria-label="UF" />
            <UInput v-model="draft.street" placeholder="Rua" aria-label="Rua" class="col-span-2" />
            <UInput v-model="draft.number" placeholder="Número" aria-label="Número" />
            <UInput v-model="draft.complement" placeholder="Complemento" aria-label="Complemento" />
            <UInput v-model="draft.neighborhood" placeholder="Bairro" aria-label="Bairro" />
            <UInput v-model="draft.city" placeholder="Cidade" aria-label="Cidade" />
          </div>
          <MemberSelect v-else-if="row.key === 'owner'" v-model="draft.owner_id" />
          <TagSelect v-else v-model="draft.tag_ids" entity="corporation" />
        </template>
      </SidebarRow>
    </dl>
  </SidebarSection>
</template>

<script setup lang="ts">
import type { EditableCorporation } from './CorporationEditModal.vue'

export interface DealCorporation extends EditableCorporation {
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
}

type Key = 'name' | 'cnpj' | 'website' | 'segment' | 'phones' | 'emails' | 'address' | 'owner' | 'tags'

const ROWS: { key: Key, label: string, icon: string }[] = [
  { key: 'name', label: 'Nome', icon: 'i-lucide-building-2' },
  { key: 'cnpj', label: 'CNPJ', icon: 'i-lucide-id-card' },
  { key: 'website', label: 'Site', icon: 'i-lucide-globe' },
  { key: 'segment', label: 'Segmento', icon: 'i-lucide-briefcase' },
  { key: 'phones', label: 'Telefones', icon: 'i-lucide-phone' },
  { key: 'emails', label: 'E-mails', icon: 'i-lucide-mail' },
  { key: 'address', label: 'Endereço', icon: 'i-lucide-map-pin' },
  { key: 'owner', label: 'Responsável', icon: 'i-lucide-user-check' },
  { key: 'tags', label: 'Etiquetas', icon: 'i-lucide-tag' }
]
const TEXT_FIELDS = ['website', 'segment', 'street', 'number', 'complement', 'neighborhood', 'city'] as const
// The text fields each row edits: each one is sent on its own when it changed.
type TextField = 'name' | 'cnpj' | 'zip_code' | 'state' | typeof TEXT_FIELDS[number]
const FIELDS: Partial<Record<Key, TextField[]>> = {
  name: ['name'],
  cnpj: ['cnpj'],
  website: ['website'],
  segment: ['segment'],
  address: ['zip_code', 'street', 'number', 'complement', 'neighborhood', 'city', 'state']
}

const props = defineProps<{ corporation: DealCorporation }>()
const emit = defineEmits<{ saved: [] }>()

const api = useApi()
const { company } = useCompany()
const { layout } = useDealSidebar()

const showEmpty = ref(false)
// 'all' edits every row; a key edits just that row.
const mode = ref<'all' | Key | null>(null)
const saving = ref(false)
const error = ref('')

function draftFrom(c: DealCorporation) {
  return {
    name: c.name,
    cnpj: c.cnpj ? formatCnpj(c.cnpj) : '',
    zip_code: c.zip_code ? formatZip(c.zip_code) : '',
    state: c.state || NO_STATE,
    ...Object.fromEntries(TEXT_FIELDS.map(field => [field, c[field]])) as Record<typeof TEXT_FIELDS[number], string>,
    owner_id: c.owner_id,
    tag_ids: c.tags.map(t => t.id),
    ...toContactRows(c)
  }
}

const draft = reactive(draftFrom(props.corporation))

const c = () => props.corporation
const filled: Record<Key, () => boolean> = {
  name: () => true,
  cnpj: () => !!c().cnpj,
  website: () => !!c().website,
  segment: () => !!c().segment,
  phones: () => c().phones.length > 0,
  emails: () => c().emails.length > 0,
  address: () => !!formatAddress(c()),
  owner: () => !!c().owner_id,
  tags: () => c().tags.length > 0
}
const visibleRows = computed(() => arrangeRows(ROWS, layout.value, 'corporation').filter(r => mode.value === 'all' || showEmpty.value || mode.value === r.key || filled[r.key]()))

function startEdit(next: 'all' | Key) {
  Object.assign(draft, draftFrom(props.corporation))
  error.value = ''
  mode.value = next
}

/** The messages for what is invalid in the given rows, or ''. */
function problems(keys: Key[]): string {
  const messages = contactRowErrors({
    phones: keys.includes('phones') ? draft.phones : undefined,
    emails: keys.includes('emails') ? draft.emails : undefined
  }).map(e => e.message)
  if (keys.includes('name') && !draft.name.trim()) messages.unshift('Informe o nome.')
  if (keys.includes('address') && !isValidZip(draft.zip_code)) messages.push(ZIP_ERROR)
  return [...new Set(messages)].join(' ')
}

/** Sends only what changed in the given rows. */
async function save(keys: Key[]) {
  if (saving.value || !company.value) return
  error.value = problems(keys)
  if (error.value) return
  saving.value = true
  try {
    const body: Record<string, unknown> = {}
    const saved = draftFrom(props.corporation)
    const contacts = fromContactRows(draft)
    const savedContacts = fromContactRows(saved)
    for (const field of keys.flatMap(key => FIELDS[key] ?? [])) {
      const value = draft[field].trim()
      if (value !== saved[field]) body[field] = value === NO_STATE ? '' : value
    }
    for (const list of ['phones', 'emails'] as const) {
      if (keys.includes(list) && !sameValue(contacts[list], savedContacts[list])) body[list] = contacts[list]
    }
    if (keys.includes('owner') && draft.owner_id !== saved.owner_id) body.owner_id = draft.owner_id
    if (keys.includes('tags') && !sameValue(draft.tag_ids, saved.tag_ids)) body.tag_ids = draft.tag_ids
    if (Object.keys(body).length) {
      await api.request(`/companies/${company.value.id}/corporations/${props.corporation.id}`, { method: 'PATCH', body })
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

const saveAll = () => save(ROWS.map(r => r.key))
const saveOne = (key: Key) => save([key])
</script>
