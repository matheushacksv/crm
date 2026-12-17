/** How the deal page's left card is laid out. A company setting: owners and admins change it. */
export interface DealSidebarLayout {
  /** Order of the movable sections: `deal`, `details`, `group:{id}`, `person`, `corporation`. */
  sections: string[]
  /** Per section: the order of its fields and the hidden ones. */
  fields: Record<string, { order: string[], hidden: string[] }>
}

export const DEFAULT_DEAL_SIDEBAR: DealSidebarLayout = { sections: [], fields: {} }

/**
 * `keys` in the saved `order`: the listed ones first, then the rest in their default order (so a new group or field
 * shows up after the arranged ones). Keys of things that no longer exist are ignored.
 */
export function applyOrder(keys: string[], order: string[]): string[] {
  const listed = [...new Set(order)].filter(key => keys.includes(key))
  return [...listed, ...keys.filter(key => !listed.includes(key))]
}

/** `keys` with the key at `index` swapped with its neighbour (`delta` -1 up, 1 down); unchanged at the ends. */
export function moveKey(keys: string[], index: number, delta: -1 | 1): string[] {
  const target = index + delta
  if (target < 0 || target >= keys.length) return keys
  const moved = [...keys]
  ;[moved[index], moved[target]] = [moved[target]!, moved[index]!]
  return moved
}

/** The rows of a section (default order) arranged by the layout, without the hidden ones. */
export function arrangeRows<T extends { key: string }>(rows: T[], layout: DealSidebarLayout, section: string): T[] {
  const { order = [], hidden = [] } = layout.fields[section] ?? {}
  return applyOrder(rows.map(row => row.key), order)
    .filter(key => !hidden.includes(key))
    .map(key => rows.find(row => row.key === key)!)
}
