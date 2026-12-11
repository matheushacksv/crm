<!-- Searches people or corporations of the active company. Typing a name that doesn't
     exist offers to create it: the pick then has `id: null` and the caller creates it on save. -->
<template>
  <UInputMenu
    v-model="model"
    v-model:search-term="search"
    v-model:open="menuOpen"
    :items="items"
    label-key="name"
    by="name"
    ignore-filter
    :create-item="{ when: 'always', position: 'bottom' }"
    :loading="loading"
    :placeholder="placeholder"
    class="w-full"
    :ui="{ base: isNew ? 'pe-20' : undefined, trailing: 'gap-1.5' }"
    @create="onCreate"
  >
    <template #trailing>
      <UBadge
        v-if="isNew"
        label="Novo"
        color="primary"
        variant="subtle"
        size="sm"
        data-testid="contact-new"
      />
      <UIcon name="i-lucide-chevron-down" class="size-5 shrink-0 text-dimmed" />
    </template>

    <template #item-label="{ item }">
      <span class="block truncate">{{ item.name }}</span>
      <span v-if="contactLine(item)" class="block truncate text-xs text-muted" data-testid="contact-line">
        {{ contactLine(item) }}
      </span>
    </template>
  </UInputMenu>
</template>

<script setup lang="ts">
export interface Phone {
  number: string
  type: string
  is_primary: boolean
}

export interface Email {
  email: string
  type: string
  is_primary: boolean
}

export interface ContactPick {
  id: number | null
  name: string
  phones: Phone[]
  emails: Email[]
}

const props = defineProps<{
  resource: 'people' | 'corporations'
  placeholder?: string
}>()

const model = defineModel<ContactPick | undefined>()
// Not saved yet: it will be created with the deal.
const isNew = computed(() => model.value?.id === null)

const api = useApi()
const { company } = useCompany()

const search = ref('')
const menuOpen = ref(false)
const items = ref<ContactPick[]>([])
const loading = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

/** Primary phone and e-mail, shown under the name: "(11) 99999-0000 · ana@acme.com". */
function contactLine({ phones, emails }: ContactPick) {
  const phone = phones.find(p => p.is_primary) ?? phones[0]
  const email = emails.find(e => e.is_primary) ?? emails[0]
  return [phone && formatPhone(phone.number), email?.email].filter(Boolean).join(' · ')
}

async function load(term: string) {
  if (!company.value) return
  loading.value = true
  try {
    const page = await api.request<Page<ContactPick>>(`/companies/${company.value.id}/${props.resource}`, {
      query: { search: term || undefined, page_size: 20 }
    })
    items.value = page.results.map(({ id, name, phones, emails }) => ({ id, name, phones, emails }))
  }
  catch {
    items.value = [] // the list stays empty; creating by name still works
  }
  finally {
    loading.value = false
  }
}

watch(search, (term) => {
  clearTimeout(timer)
  timer = setTimeout(() => load(term.trim()), 250)
})

onMounted(() => load(''))
onBeforeUnmount(() => clearTimeout(timer))

function onCreate(name: string) {
  const pick = { id: null, name: name.trim(), phones: [], emails: [] }
  items.value = [pick, ...items.value]
  model.value = pick
  menuOpen.value = false
}
</script>
