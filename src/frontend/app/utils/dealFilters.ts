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
/** Where a saved filter lives: the kanban's ones and the list's ones never mix. */
export type FilterScope = 'funnel' | 'list'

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
  editable?: boolean // a saved filter the user may change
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

export function savedFilter(filter: SavedFilter, editable = false): FunnelFilter {
  return { key: `saved:${filter.id}`, label: filter.name, conditions: filter.conditions, editable }
}

// ---------- the custom filter form: what each field and operator takes ----------

export type FilterEntity = DealCondition['entity']
export type FieldKind = 'text' | 'cpf' | 'cnpj' | 'number' | 'status' | 'state' | 'stage' | 'member' | 'tag' | 'date'
/** What the value input looks like for an operator. */
export type ValueShape = 'none' | 'one' | 'many' | 'days'

export const FILTER_ENTITIES: { value: FilterEntity, label: string }[] = [
  { value: 'deal', label: 'Negócio' },
  { value: 'person', label: 'Pessoa' },
  { value: 'corporation', label: 'Empresa' }
]

type FieldDef = { value: string, label: string, kind: FieldKind }

const created: FieldDef = { value: 'created_at', label: 'Data de criação', kind: 'date' }
const contactFields = (document: FieldDef, ...extra: FieldDef[]): FieldDef[] => [
  { value: 'name', label: 'Nome', kind: 'text' },
  document,
  ...extra,
  { value: 'email', label: 'E-mail', kind: 'text' },
  { value: 'phone', label: 'Telefone', kind: 'text' },
  { value: 'owner', label: 'Responsável', kind: 'member' },
  { value: 'tags', label: 'Etiquetas', kind: 'tag' },
  created
]

/** Mirrors `FIELDS` in the backend's `app/deals/conditions.py`. */
export const FILTER_FIELDS: Record<FilterEntity, FieldDef[]> = {
  deal: [
    { value: 'status', label: 'Status', kind: 'status' },
    { value: 'name', label: 'Título', kind: 'text' },
    { value: 'value', label: 'Valor', kind: 'number' },
    { value: 'stage', label: 'Etapa', kind: 'stage' },
    { value: 'owner', label: 'Responsável', kind: 'member' },
    { value: 'tags', label: 'Etiquetas', kind: 'tag' },
    { value: 'lost_reason', label: 'Motivo da perda', kind: 'text' },
    { value: 'lost_reason_detail', label: 'Detalhe do motivo da perda', kind: 'text' },
    created,
    { value: 'updated_at', label: 'Última atualização', kind: 'date' },
    { value: 'won_at', label: 'Data de ganho', kind: 'date' },
    { value: 'lost_at', label: 'Data de perda', kind: 'date' },
    { value: 'closed_at', label: 'Data de fechamento', kind: 'date' },
    { value: 'stage_changed_at', label: 'Mudança de etapa', kind: 'date' },
    { value: 'next_activity_at', label: 'Próxima atividade', kind: 'date' },
    { value: 'last_activity_at', label: 'Última atividade', kind: 'date' }
  ],
  person: contactFields({ value: 'cpf', label: 'CPF', kind: 'cpf' }),
  corporation: contactFields(
    { value: 'cnpj', label: 'CNPJ', kind: 'cnpj' },
    { value: 'segment', label: 'Segmento', kind: 'text' },
    { value: 'city', label: 'Cidade', kind: 'text' },
    { value: 'state', label: 'UF', kind: 'state' }
  )
}

type OperatorDef = { value: string, label: string, shape: ValueShape }

const op = (value: string, label: string, shape: ValueShape = 'one'): OperatorDef => ({ value, label, shape })
const EMPTY = [op('is_empty', 'está vazio', 'none'), op('is_not_empty', 'não está vazio', 'none')]
const EQUALITY = [op('is', 'é'), op('is_not', 'não é'), op('is_any_of', 'é qualquer de', 'many')]
const DOCUMENT = [op('is', 'é'), op('is_not', 'não é'), op('contains', 'contém'), ...EMPTY]

/** Mirrors `KINDS` in `app/deals/conditions.py` (choice → status/state, id → stage). */
export const OPERATORS: Record<FieldKind, OperatorDef[]> = {
  text: [op('is', 'é'), op('is_not', 'não é'), op('contains', 'contém'), op('not_contains', 'não contém'), ...EMPTY],
  cpf: DOCUMENT,
  cnpj: DOCUMENT,
  number: [
    op('eq', 'é igual a'), op('ne', 'é diferente de'), op('gt', 'maior que'),
    op('gte', 'maior ou igual a'), op('lt', 'menor que'), op('lte', 'menor ou igual a')
  ],
  status: EQUALITY,
  state: EQUALITY,
  stage: EQUALITY,
  member: [...EQUALITY, ...EMPTY],
  tag: [op('has', 'tem'), op('not_has', 'não tem'), op('has_any_of', 'tem qualquer de', 'many'), ...EMPTY],
  date: [
    op('on', 'é em'), op('before', 'antes de'), op('after', 'depois de'),
    op('last_days', 'nos últimos (dias)', 'days'), op('next_days', 'nos próximos (dias)', 'days'), ...EMPTY
  ]
}

export const STATUS_ITEMS = [
  { value: 'open', label: 'Aberto' },
  { value: 'won', label: 'Ganho' },
  { value: 'lost', label: 'Perdido' }
]

export const STATE_ITEMS = 'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'
  .split(' ').map(uf => ({ value: uf, label: uf }))

export function fieldDef(condition: Pick<DealCondition, 'entity' | 'field'>): FieldDef {
  return FILTER_FIELDS[condition.entity].find(f => f.value === condition.field) ?? FILTER_FIELDS[condition.entity][0]!
}

export function operatorDef(condition: DealCondition): OperatorDef {
  const ops = OPERATORS[fieldDef(condition).kind]
  return ops.find(o => o.value === condition.operator) ?? ops[0]!
}

/** A blank value for an operator's shape. */
export function emptyValue(shape: ValueShape): unknown {
  return shape === 'many' ? [] : shape === 'days' ? 7 : shape === 'none' ? undefined : null
}

/** The first field of an entity with its first operator: what a row resets to. */
export function newCondition(entity: FilterEntity = 'deal'): DealCondition {
  const field = FILTER_FIELDS[entity][0]!
  const operator = OPERATORS[field.kind][0]!
  return { entity, field: field.value, operator: operator.value, value: field.kind === 'status' ? 'open' : emptyValue(operator.shape) }
}

/** A row the backend would refuse for a missing value; the form says so before sending. */
export function isIncomplete(condition: DealCondition): boolean {
  const { shape } = operatorDef(condition)
  const v = condition.value
  if (shape === 'none') return false
  if (shape === 'many') return !Array.isArray(v) || v.length === 0
  return v === null || v === undefined || String(v).trim() === ''
}
