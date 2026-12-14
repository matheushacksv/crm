<!-- Picks tags of one entity; typing a new name opens the tag modal to create it (an existing name is just picked). -->
<template>
  <USelectMenu
    v-model="tagIds"
    v-model:open="menuOpen"
    :items="items"
    value-key="value"
    multiple
    :create-item="{ when: 'always', position: 'bottom' }"
    placeholder="Selecione ou crie"
    class="w-full"
    @create="onCreate"
  >
    <template #item-leading="{ item }">
      <span class="size-2.5 shrink-0 rounded-full" :style="{ backgroundColor: item.color }" />
    </template>
  </USelectMenu>
  <TagCreateModal v-model:open="modalOpen" :entity="entity" :name="modalName" @created="pick" />
</template>

<script setup lang="ts">
import type { Tag } from './TagCreateModal.vue'

const props = defineProps<{ entity: 'deal' | 'person' | 'corporation' }>()
const tagIds = defineModel<number[]>({ required: true })

const api = useApi()
const { company } = useCompany()

const tags = ref<Tag[]>([])
const menuOpen = ref(false)
const modalOpen = ref(false)
const modalName = ref('')

const items = computed(() => tags.value.map(t => ({ label: t.name, value: t.id, color: t.color })))

onMounted(async () => {
  if (!company.value) return
  try {
    const page = await api.request<Page<Tag>>(`/companies/${company.value.id}/tags`, {
      query: { page_size: 100, entity: props.entity }
    })
    tags.value = page.results
  }
  catch {
    tags.value = [] // the picked ones stay; creating still works
  }
})

function onCreate(name: string) {
  menuOpen.value = false
  const existing = tags.value.find(t => t.name.toLowerCase() === name.trim().toLowerCase())
  if (existing) return pick(existing)
  modalName.value = name
  modalOpen.value = true
}

function pick(tag: Tag) {
  if (!tags.value.some(t => t.id === tag.id)) tags.value = [...tags.value, tag]
  if (!tagIds.value.includes(tag.id)) tagIds.value = [...tagIds.value, tag.id]
}
</script>
