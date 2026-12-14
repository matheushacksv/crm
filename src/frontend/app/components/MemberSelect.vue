<!-- Picks a member of the active company as the owner, or nobody (null). -->
<template>
  <USelect v-model="value" :items="items" class="w-full" />
</template>

<script setup lang="ts">
interface Member {
  user_id: number
  email: string
  name: string | null
}

const owner = defineModel<number | null>({ required: true })

// USelect can't hold null as an item value: "nobody" is 0 here.
const NONE = 0

const api = useApi()
const { company } = useCompany()

const members = ref<Member[]>([])
const value = computed({
  get: () => owner.value ?? NONE,
  set: (id: number) => (owner.value = id || null)
})
const items = computed(() => [
  { value: NONE, label: 'Sem responsável' },
  ...members.value.map(m => ({ label: m.name || m.email, value: m.user_id }))
])

onMounted(async () => {
  if (!company.value) return
  try {
    const page = await api.request<Page<Member>>(`/companies/${company.value.id}/members`, { query: { page_size: 100 } })
    members.value = page.results
  }
  catch {
    members.value = [] // only "Sem responsável" is offered
  }
})
</script>
