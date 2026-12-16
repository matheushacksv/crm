/** What the funnel cards and their tooltip show. A company setting: owners and admins change it. */
export type DealCardField = 'tags' | 'contact' | 'owner' | 'value'
export type DealTooltipField = 'tags' | 'value' | 'contact' | 'owner' | 'stage_time' | 'created_at' | 'updated_at'

export interface DealCardLayout {
  card: DealCardField[]
  tooltip: DealTooltipField[]
}

/** Same defaults as the backend (companies.models.default_deal_card). The title is always shown. */
export const DEFAULT_DEAL_CARD: DealCardLayout = {
  card: ['tags', 'contact', 'owner'],
  tooltip: ['tags', 'value', 'contact', 'owner', 'stage_time']
}

export const DEAL_CARD_FIELDS: { value: DealCardField, label: string }[] = [
  { value: 'tags', label: 'Etiquetas' },
  { value: 'contact', label: 'Empresa / pessoa' },
  { value: 'owner', label: 'Proprietário' },
  { value: 'value', label: 'Valor' }
]

export const DEAL_TOOLTIP_FIELDS: { value: DealTooltipField, label: string }[] = [
  { value: 'tags', label: 'Etiquetas' },
  { value: 'value', label: 'Valor' },
  { value: 'contact', label: 'Empresa / pessoa' },
  { value: 'owner', label: 'Proprietário' },
  { value: 'stage_time', label: 'Tempo na etapa' },
  { value: 'created_at', label: 'Data de criação' },
  { value: 'updated_at', label: 'Última atualização' }
]

export interface DealTag {
  id: number
  name: string
  color: string
}

/** A deal as the funnel lists it (GET /deals). */
export interface BoardDeal {
  id: number
  name: string
  value: string
  stage_id: number
  person_id: number | null
  person_name: string | null
  corporation_id: number | null
  corporation_name: string | null
  owner_name: string | null
  tags: DealTag[]
  stage_changed_at: string | null
  next_activity_date: string | null // earliest pending activity
  next_activity_time: string | null
  created_at: string
  updated_at: string
  last_activity_updated_at: string | null // last activity created, edited or completed
  status: 'open' | 'won' | 'lost'
}

const DAY = 86_400_000

type Changes = Pick<BoardDeal, 'updated_at' | 'last_activity_updated_at'>

/** Milliseconds since the last change to the deal or to its activities. */
function idleMs(deal: Changes, now: Date): number {
  const last = Math.max(Date.parse(deal.updated_at), deal.last_activity_updated_at ? Date.parse(deal.last_activity_updated_at) : 0)
  return now.getTime() - last
}

/** Stagnated: more than `rottingDays` without a change to the deal or to its activities. */
export function isRotting(deal: Changes, rottingDays: number | null, now = new Date()): boolean {
  return !!rottingDays && idleMs(deal, now) > rottingDays * DAY
}

/** Whole days without a change: the number on a stagnated card. */
export function idleDays(deal: Changes, now = new Date()): number {
  return Math.floor(idleMs(deal, now) / DAY)
}

export function dealContact(deal: BoardDeal): string {
  return [deal.corporation_name, deal.person_name].filter(Boolean).join(' · ')
}
