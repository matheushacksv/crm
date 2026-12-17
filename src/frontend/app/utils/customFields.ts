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
}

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
