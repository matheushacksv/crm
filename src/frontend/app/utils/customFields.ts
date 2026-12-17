import { apiErrorStatus } from './apiError'
import { formatMoney } from './format'

export type FieldEntity = 'deal' | 'person' | 'corporation'
export type FieldType = 'text' | 'long_text' | 'number' | 'money' | 'date' | 'boolean' | 'single_option' | 'multiple_options' | 'user'

export interface FieldOption {
  id: number
  label: string
}

export interface CustomField {
  id: number
  entity: FieldEntity
  key: string
  name: string
  field_type: FieldType
  position: number
  options: FieldOption[]
  group_id: number | null
  is_important: boolean
  is_required: boolean
  all_stages: boolean
  stage_ids: number[]
}

export interface FieldGroup {
  id: number
  entity: FieldEntity
  name: string
  position: number
}

// Deal fields only. Important ones go to the top of the deal page. The stages (`all_stages` or `stage_ids`) are
// where a custom field appears, and where a standard field is required; `is_required` blocks entering them empty.
export interface FieldRules {
  is_important: boolean
  is_required: boolean
  all_stages: boolean
  stage_ids: number[]
}

export type StandardKey = 'value' | 'person' | 'corporation' | 'owner' | 'tags'

export interface StandardRule extends FieldRules {
  key: StandardKey
}

// Built-in fields as shown in settings. `key`: the deal fields whose rules can be set; `always`: always required.
export interface StandardField {
  name: string
  type: string
  key?: StandardKey
  always?: boolean
}

export const STANDARD_FIELDS: Record<FieldEntity, StandardField[]> = {
  deal: [
    { name: 'Nome', type: 'Texto', always: true },
    { name: 'Funil e etapa', type: 'Etapa', always: true },
    { name: 'Valor', type: 'Valor (R$)', key: 'value' },
    { name: 'Pessoa', type: 'Pessoa', key: 'person' },
    { name: 'Empresa', type: 'Empresa', key: 'corporation' },
    { name: 'Responsável', type: 'Usuário', key: 'owner' },
    { name: 'Etiquetas', type: 'Etiquetas', key: 'tags' }
  ],
  person: [
    { name: 'Nome', type: 'Texto' },
    { name: 'CPF', type: 'CPF' },
    { name: 'Telefones', type: 'Telefone' },
    { name: 'E-mails', type: 'E-mail' },
    { name: 'Empresa', type: 'Empresa' },
    { name: 'Responsável', type: 'Usuário' },
    { name: 'Etiquetas', type: 'Etiquetas' }
  ],
  corporation: [
    { name: 'Nome', type: 'Texto' },
    { name: 'CNPJ', type: 'CNPJ' },
    { name: 'Site', type: 'Texto' },
    { name: 'Segmento', type: 'Texto' },
    { name: 'Telefones', type: 'Telefone' },
    { name: 'E-mails', type: 'E-mail' },
    { name: 'Endereço', type: 'Endereço' },
    { name: 'Responsável', type: 'Usuário' },
    { name: 'Etiquetas', type: 'Etiquetas' }
  ]
}

export interface RulePipeline {
  id: number
  name: string
  stages: { id: number, name: string }[]
}

export const allStageIds = (pipelines: RulePipeline[]) => pipelines.flatMap(p => p.stages.map(s => s.id))

/** The checked stages of a rule: every stage when it covers all of them. */
export const checkedStages = (rules: FieldRules | undefined, pipelines: RulePipeline[]) =>
  !rules || rules.all_stages ? allStageIds(pipelines) : [...rules.stage_ids]

/** The rule to save from the checked stages: every stage checked means "all", so new stages join too. */
export function rulesBody(important: boolean, required: boolean, checked: number[], pipelines: RulePipeline[]): FieldRules {
  const all = allStageIds(pipelines).every(id => checked.includes(id))
  return { is_important: important, is_required: required, all_stages: all, stage_ids: all ? [] : checked }
}

/** "Funil › Etapa" names of the given stages, in pipeline/stage order. */
export const stageNames = (ids: number[], pipelines: RulePipeline[]) =>
  pipelines.flatMap(p => p.stages.filter(s => ids.includes(s.id)).map(s => `${p.name} › ${s.name}`))

export const stagesLabel = (rules: FieldRules, pipelines: RulePipeline[]) =>
  rules.all_stages ? 'Todas' : stageNames(rules.stage_ids, pipelines).join(', ') || '—'

export const FIELD_ENTITIES: { value: FieldEntity, label: string }[] = [
  { value: 'deal', label: 'Negócios' },
  { value: 'person', label: 'Pessoas' },
  { value: 'corporation', label: 'Empresas' }
]

export const FIELD_TYPES: { value: FieldType, label: string }[] = [
  { value: 'text', label: 'Texto' },
  { value: 'long_text', label: 'Texto longo' },
  { value: 'number', label: 'Número' },
  { value: 'money', label: 'Valor (R$)' },
  { value: 'date', label: 'Data' },
  { value: 'boolean', label: 'Sim/Não' },
  { value: 'single_option', label: 'Opção única' },
  { value: 'multiple_options', label: 'Várias opções' },
  { value: 'user', label: 'Usuário' }
]

export const hasOptions = (type: FieldType) => type === 'single_option' || type === 'multiple_options'

export const fieldTypeLabel = (type: FieldType) => FIELD_TYPES.find(t => t.value === type)?.label ?? type

export const isEmptyValue = (value: unknown) =>
  value === null || value === undefined || value === '' || (Array.isArray(value) && !value.length)

const NUMBER = new Intl.NumberFormat('pt-BR')

/** A stored value as shown to people. `memberName` resolves `user` fields. */
export function formatFieldValue(field: CustomField, value: unknown, memberName?: (id: number) => string | undefined): string {
  if (isEmptyValue(value)) return '—'
  switch (field.field_type) {
    case 'number': return NUMBER.format(Number(value))
    case 'money': return formatMoney(value as string | number)
    case 'date': return String(value).split('-').reverse().join('/') // not `new Date()`: "YYYY-MM-DD" would be read as UTC
    case 'boolean': return value ? 'Sim' : 'Não'
    case 'single_option': return field.options.find(o => o.id === value)?.label ?? '—'
    case 'multiple_options':
      return field.options.filter(o => (value as number[]).includes(o.id)).map(o => o.label).join(', ') || '—'
    case 'user': return memberName?.(value as number) ?? '—'
    default: return String(value)
  }
}

const REQUIRED_ERROR = 'Fill in the required fields for this stage'

/** The API's 422 for moving a deal into a stage whose required fields are empty. */
export function isRequiredFieldsError(error: unknown): boolean {
  if (apiErrorStatus(error) !== 422) return false
  const detail = (error as { data?: { detail?: unknown } }).data?.detail
  return typeof detail === 'string' && detail.startsWith(REQUIRED_ERROR)
}

export interface RequiredCheckDeal {
  value: string
  person_id: number | null
  corporation_id: number | null
  owner_id: number | null
  tags: { id: number }[]
  custom_fields: Record<string, unknown>
}

export const STANDARD_ORDER: StandardKey[] = ['value', 'person', 'corporation', 'owner', 'tags']

const appliesTo = (rules: FieldRules, stageId: number) => rules.is_required && (rules.all_stages || rules.stage_ids.includes(stageId))

/** A new deal has nothing yet, so what it would miss is everything the stage requires. */
export const BLANK_DEAL: RequiredCheckDeal = { value: '0', person_id: null, corporation_id: null, owner_id: null, tags: [], custom_fields: {} }

/** The required fields of `stageId` that the deal leaves empty (mirror of the backend's `missing_required_fields`). */
export function missingRequired(deal: RequiredCheckDeal, stageId: number, fields: CustomField[], standard: StandardRule[]) {
  const empty: Record<StandardKey, boolean> = {
    value: Number(deal.value) === 0,
    person: deal.person_id === null,
    corporation: deal.corporation_id === null,
    owner: deal.owner_id === null,
    tags: deal.tags.length === 0
  }
  const applying = new Set(standard.filter(r => appliesTo(r, stageId)).map(r => r.key))
  return {
    standard: STANDARD_ORDER.filter(key => applying.has(key) && empty[key]),
    custom: fields
      .filter(f => appliesTo(f, stageId) && isEmptyValue(deal.custom_fields[f.key]))
      .sort((a, b) => a.position - b.position)
  }
}

/** The groups (by position) with their fields, leaving out the empty ones. */
export function groupedFields(fields: CustomField[], groups: FieldGroup[]) {
  return [...groups]
    .sort((a, b) => a.position - b.position)
    .map(group => ({ ...group, fields: fields.filter(f => f.group_id === group.id) }))
    .filter(group => group.fields.length)
}
