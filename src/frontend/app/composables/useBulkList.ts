import type { TableColumn } from '@nuxt/ui'
import type { Ref } from 'vue'
import { UCheckbox } from '#components'

interface Row {
  id: number
  name: string
}

/**
 * A list that grows as its table scrolls (`data` is the first page, refetched when the list changes),
 * with rows picked one by one or, once "all" is on, every row that matches minus the ones left out.
 */
export function useBulkList<T extends Row>(options: {
  data: Ref<Page<T> | null | undefined>
  fetchPage: (page: number) => Promise<Page<T>>
  loadError: string
}) {
  const { data, fetchPage } = options
  const toast = useToast()

  const rows = ref(data.value?.results ?? []) as Ref<T[]>
  const total = computed(() => data.value?.count ?? 0)
  const hasMore = computed(() => rows.value.length < total.value)
  const loadingMore = ref(false)
  let pagesLoaded = 1

  const picked = ref(new Set<number>())
  const allPicked = ref(false)
  const isPicked = (id: number) => allPicked.value !== picked.value.has(id)
  const pickedCount = computed(() => allPicked.value ? total.value - picked.value.size : picked.value.size)

  function clearSelection() {
    allPicked.value = false
    picked.value = new Set()
  }

  watch(data, (first) => {
    rows.value = first?.results ?? []
    pagesLoaded = 1
    clearSelection()
  })

  async function loadMore() {
    if (loadingMore.value || !hasMore.value) return
    loadingMore.value = true
    const first = data.value
    try {
      const next = await fetchPage(pagesLoaded + 1)
      if (data.value !== first) return // the list was reloaded meanwhile
      rows.value.push(...next.results)
      pagesLoaded++
    } catch (err) {
      toast.add({ title: options.loadError, description: apiErrorMessage(err), color: 'error' })
    } finally {
      loadingMore.value = false
    }
  }

  // The table scrolls inside the panel, not the page.
  function onTableScroll(event: Event) {
    const el = event.target as HTMLElement
    if (el.scrollHeight - el.scrollTop - el.clientHeight < 200) loadMore()
  }

  function togglePicked(id: number) {
    const next = new Set(picked.value)
    if (!next.delete(id)) next.add(id)
    picked.value = next
  }

  function toggleAll() {
    if (pickedCount.value) return clearSelection()
    allPicked.value = true
    picked.value = new Set()
  }

  /** The bulk API's `selection`; `filters` are the list's own, sent when "all" is on. */
  function selection(filters: Record<string, unknown>) {
    return allPicked.value ? { all: true, ...filters, exclude_ids: [...picked.value] } : { ids: [...picked.value] }
  }

  const selectColumn: TableColumn<T> = {
    id: 'select',
    header: () => h(UCheckbox, {
      'modelValue': !pickedCount.value ? false : pickedCount.value === total.value ? true : 'indeterminate',
      'aria-label': 'Selecionar todos',
      'data-testid': 'select-all',
      'onUpdate:modelValue': toggleAll
    }),
    cell: ({ row }) => h(UCheckbox, {
      'modelValue': isPicked(row.original.id),
      'aria-label': `Selecionar ${row.original.name}`,
      'data-testid': 'select-row',
      'onUpdate:modelValue': () => togglePicked(row.original.id)
    })
  }

  return { rows, hasMore, loadingMore, loadMore, onTableScroll, pickedCount, clearSelection, selection, selectColumn }
}
