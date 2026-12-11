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
    @create="onCreate"
  />
</template>

<script setup lang="ts">
export interface ContactPick {
  id: number | null
  name: string
}

const props = defineProps<{
  resource: 'people' | 'corporations'
  placeholder?: string
}>()

const model = defineModel<ContactPick | undefined>()

const api = useApi()
const { company } = useCompany()

const search = ref('')
const menuOpen = ref(false)
const items = ref<ContactPick[]>([])
const loading = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined

async function load(term: string) {
  if (!company.value) return
  loading.value = true
  try {
    const page = await api.request<Page<ContactPick>>(`/companies/${company.value.id}/${props.resource}`, {
      query: { search: term || undefined, page_size: 20 }
    })
    items.value = page.results.map(({ id, name }) => ({ id, name }))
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
  const pick = { id: null, name: name.trim() }
  items.value = [pick, ...items.value]
  model.value = pick
  menuOpen.value = false
}
</script>
