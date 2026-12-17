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
  is_important: boolean
  required_stage_ids: number[]
}

// Deal fields only: important ones go to the top of the deal page; required ones block entering the stages.
export interface FieldRules {
  is_important: boolean
  required_stage_ids: number[]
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

/** Stage picker items, one labelled group per pipeline. */
export const stagePickerItems = (pipelines: RulePipeline[]): { type?: 'label', label: string, value?: number }[][] =>
  pipelines.map(p => [{ type: 'label', label: p.name }, ...p.stages.map(s => ({ label: s.name, value: s.id }))])

/** "Funil › Etapa" names of the given stages, in pipeline/stage order. */
export const stageNames = (ids: number[], pipelines: RulePipeline[]) =>
  pipelines.flatMap(p => p.stages.filter(s => ids.includes(s.id)).map(s => `${p.name} › ${s.name}`))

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
