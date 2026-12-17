<!-- The "Pessoa" section of the deal page: the linked person's own data, edited in place. -->
<template>
  <SidebarSection
    v-model:show-empty="showEmpty"
    title="Pessoa"
    section-key="person"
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
        <NuxtLink v-if="row.key === 'name'" :to="`/people/${person.id}`" class="text-primary hover:underline">
          {{ person.name }}
        </NuxtLink>
        <template v-else-if="row.key === 'cpf'">
          {{ formatCpf(person.cpf) }}
        </template>
        <ContactValues v-else-if="row.key === 'phones' || row.key === 'emails'" :kind="row.key" :phones="person.phones" :emails="person.emails" />
        <NuxtLink v-else-if="row.key === 'corporation'" :to="`/corporations/${person.corporation_id}`" class="text-primary hover:underline">
          {{ person.corporation_name }}
        </NuxtLink>
        <template v-else-if="row.key === 'owner'">
          {{ person.owner_name }}
        </template>
        <TagChips v-else :tags="person.tags" />

        <template #editor>
          <UInput v-if="row.key === 'name'" v-model="draft.name" aria-label="Nome" autofocus class="w-full" />
          <UInput v-else-if="row.key === 'cpf'" v-model="draft.cpf" placeholder="000.000.000-00" inputmode="numeric" aria-label="CPF" class="w-full" />
          <ContactRows v-else-if="row.key === 'phones' || row.key === 'emails'" v-model="draft[row.key]" :kind="row.key" compact />
          <div v-else-if="row.key === 'corporation'" class="flex gap-1">
            <ContactPicker v-model="draft.corporation" resource="corporations" placeholder="Buscar ou criar empresa" />
            <UButton
              v-if="draft.corporation"
              icon="i-lucide-x"
              color="neutral"
              variant="ghost"
              aria-label="Remover empresa"
              data-testid="clear-corporation"
              @click="draft.corporation = undefined"
            />
          </div>
          <MemberSelect v-else-if="row.key === 'owner'" v-model="draft.owner_id" />
          <TagSelect v-else v-model="draft.tag_ids" entity="person" />
        </template>
      </SidebarRow>
    </dl>
  </SidebarSection>
</template>

<script setup lang="ts">
import type { ContactPick } from './ContactPicker.vue'
import type { EditablePerson } from './PersonEditModal.vue'

export interface DealPerson extends EditablePerson {
  owner_name: string | null
  tags: { id: number, name: string, color: string }[]
}

type Key = 'name' | 'cpf' | 'phones' | 'emails' | 'corporation' | 'owner' | 'tags'

const ROWS: { key: Key, label: string, icon: string }[] = [
  { key: 'name', label: 'Nome', icon: 'i-lucide-user' },
  { key: 'cpf', label: 'CPF', icon: 'i-lucide-id-card' },
  { key: 'phones', label: 'Telefones', icon: 'i-lucide-phone' },
  { key: 'emails', label: 'E-mails', icon: 'i-lucide-mail' },
  { key: 'corporation', label: 'Empresa', icon: 'i-lucide-building-2' },
  { key: 'owner', label: 'Responsável', icon: 'i-lucide-user-check' },
  { key: 'tags', label: 'Etiquetas', icon: 'i-lucide-tag' }
]

const props = defineProps<{ person: DealPerson }>()
const emit = defineEmits<{ saved: [] }>()

const api = useApi()
const { company } = useCompany()
const { layout } = useDealSidebar()

const showEmpty = ref(false)
// 'all' edits every row; a key edits just that row.
const mode = ref<'all' | Key | null>(null)
const saving = ref(false)
const error = ref('')

function draftFrom(person: DealPerson) {
  return {
    name: person.name,
    cpf: person.cpf ? formatCpf(person.cpf) : '',
    corporation: person.corporation_id
      ? { id: person.corporation_id, name: person.corporation_name ?? '', phones: [], emails: [] } as ContactPick
      : undefined,
    owner_id: person.owner_id,
    tag_ids: person.tags.map(t => t.id),
    ...toContactRows(person)
  }
}

const draft = reactive(draftFrom(props.person))

const filled: Record<Key, () => boolean> = {
  name: () => true,
  cpf: () => !!props.person.cpf,
  phones: () => props.person.phones.length > 0,
  emails: () => props.person.emails.length > 0,
  corporation: () => !!props.person.corporation_id,
  owner: () => !!props.person.owner_id,
  tags: () => props.person.tags.length > 0
}
const visibleRows = computed(() => arrangeRows(ROWS, layout.value, 'person').filter(r => mode.value === 'all' || showEmpty.value || mode.value === r.key || filled[r.key]()))

function startEdit(next: 'all' | Key) {
  Object.assign(draft, draftFrom(props.person))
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
  return [...new Set(messages)].join(' ')
}

/** The picked corporation's id, creating it first when it's new; kept on the pick so a retry doesn't repeat it. */
async function corporationId(): Promise<number | null> {
  const pick = draft.corporation
  if (!pick) return null
  if (pick.id === null) {
    const created = await api.request<ContactPick>(`/companies/${company.value!.id}/corporations`, {
      method: 'POST',
      body: { name: pick.name }
    })
    pick.id = created.id
  }
  return pick.id
}

/** Sends only what changed in the given rows. */
async function save(keys: Key[]) {
  if (saving.value || !company.value) return
  error.value = problems(keys)
  if (error.value) return
  saving.value = true
  try {
    const body: Record<string, unknown> = {}
    const saved = draftFrom(props.person)
    const contacts = fromContactRows(draft)
    const savedContacts = fromContactRows(saved)
    if (keys.includes('name') && draft.name.trim() !== saved.name) body.name = draft.name.trim()
    if (keys.includes('cpf') && draft.cpf.trim() !== saved.cpf) body.cpf = draft.cpf.trim()
    for (const list of ['phones', 'emails'] as const) {
      if (keys.includes(list) && !sameValue(contacts[list], savedContacts[list])) body[list] = contacts[list]
    }
    if (keys.includes('corporation') && draft.corporation?.id !== saved.corporation?.id) body.corporation_id = await corporationId()
    if (keys.includes('owner') && draft.owner_id !== saved.owner_id) body.owner_id = draft.owner_id
    if (keys.includes('tags') && !sameValue(draft.tag_ids, saved.tag_ids)) body.tag_ids = draft.tag_ids
    if (Object.keys(body).length) {
      await api.request(`/companies/${company.value.id}/people/${props.person.id}`, { method: 'PATCH', body })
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
