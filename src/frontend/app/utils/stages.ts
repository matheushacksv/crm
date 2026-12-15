export interface StageEntry {
  stage_id: number
  entered_at: string
}

const DAY = 86_400_000

/** Whole days a deal spent in each stage: an entry lasts until the next one, the last until `now`. */
export function stageDays(entries: StageEntry[], now = new Date()): Map<number, number> {
  const spent = new Map<number, number>()
  entries.forEach((entry, i) => {
    const end = i + 1 < entries.length ? Date.parse(entries[i + 1]!.entered_at) : now.getTime()
    spent.set(entry.stage_id, (spent.get(entry.stage_id) ?? 0) + end - Date.parse(entry.entered_at))
  })
  return new Map([...spent].map(([id, ms]) => [id, Math.floor(ms / DAY)]))
}
