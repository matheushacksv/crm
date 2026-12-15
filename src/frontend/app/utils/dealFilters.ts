/** The backend's deal condition language (`app/deals/conditions.py`), as the `conditions` query param takes it. */
export interface DealCondition {
  entity: 'deal' | 'person' | 'corporation'
  field: string
  operator: string
  value?: unknown
}

export interface DealConditions {
  all: DealCondition[]
  any: DealCondition[]
}

/** A saved ("custom") filter, GET /companies/{id}/filters. */
export interface SavedFilter {
  id: number
  name: string
  visibility: 'private' | 'company'
  conditions: DealConditions
  owner_id: number | null
  owner_name: string | null
}

export interface FilterMember {
  user_id: number
  email: string
  name: string | null
}

/** Something the funnel can be filtered by; `key` is what the cookie and the favorites store. */
export interface FunnelFilter {
  key: string
  label: string
  conditions: DealConditions
}

const status = (value: string): DealCondition => ({ entity: 'deal', field: 'status', operator: 'is', value })
const OPEN = status('open')

export const DEFAULT_FILTER = 'open'

export const BUILTIN_FILTERS: FunnelFilter[] = [
  { key: 'open', label: 'Todos os negócios abertos', conditions: { all: [OPEN], any: [] } },
  { key: 'won', label: 'Negócios ganhos', conditions: { all: [status('won')], any: [] } },
  { key: 'lost', label: 'Negócios perdidos', conditions: { all: [status('lost')], any: [] } },
  { key: 'all', label: 'Todos os negócios', conditions: { all: [], any: [] } },
  {
    key: 'overdue',
    label: 'Com atividade atrasada',
    conditions: { all: [OPEN, { entity: 'deal', field: 'next_activity_at', operator: 'before', value: 'today' }], any: [] }
  },
  {
    key: 'unscheduled',
    label: 'Sem atividade agendada',
    conditions: { all: [OPEN, { entity: 'deal', field: 'next_activity_at', operator: 'is_empty' }], any: [] }
  }
]

export function userFilter(member: FilterMember): FunnelFilter {
  return {
    key: `user:${member.user_id}`,
    label: member.name || member.email,
    conditions: { all: [OPEN, { entity: 'deal', field: 'owner', operator: 'is', value: member.user_id }], any: [] }
  }
}

export function savedFilter(filter: SavedFilter): FunnelFilter {
  return { key: `saved:${filter.id}`, label: filter.name, conditions: filter.conditions }
}
