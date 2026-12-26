export type Kind = 'number' | 'text' | 'date' | 'bool' | 'duration'

export interface Column {
  name: string
  kind: Kind
  dtype: string
  missing: number
  missing_pct: number
  unique: number
  spark: number[]
  edges?: number[]
  top?: { value: any; count: number }[]
  [stat: string]: any
}

export interface Step {
  id: string
  op: string
  params: Params
  title: string
  code: string
  rows: number
  cols: number
}

export interface Meta {
  id: string
  name: string
  var: string
  rows: number
  cols: number
  version: number
  columns: Column[]
  steps: Step[]
  cursor: number
  memory: number
  source: { shown: string; origin: string; options: Params }
  load_code: string
  notes: string[]
}

export interface Brief {
  id: string
  name: string
  var: string
  origin: string
}

export type Params = Record<string, any>

export interface Option {
  value: string
  label: string
  hint?: string
  kinds?: Kind[] | null
}

export interface FieldSpec {
  type: string
  name: string
  label: string
  kinds?: Kind[]
  default?: any
  options?: Option[]
  style?: 'cards' | 'segment' | 'palette'
  show?: Record<string, any[]>
  optional?: boolean
  help?: string
  placeholder?: string
  unit?: string
  min?: number
  max?: number
  step?: number
  of?: string
  only_missing?: boolean
  only_if_date?: string
  ordered?: boolean
  left?: string
  right?: string
  left_columns?: boolean
  other?: string
}

export interface OpSpec {
  id: string
  title: string
  area: 'clean' | 'shape'
  group: string
  icon: string
  blurb: string
  fields: FieldSpec[]
  keywords: string
  new_table: boolean
}

export interface ChartSpec {
  id: string
  title: string
  group: string
  blurb: string
  fields: FieldSpec[]
}

export interface Boot {
  version: string
  desktop: boolean
  ops: OpSpec[]
  charts: ChartSpec[]
  look: FieldSpec[]
  palettes: Record<string, string[] | null>
  studies: OpSpec[]
  samples: { id: string; name: string; about: string; size: string }[]
  kpis: Record<string, string>
  formats: { id: string; name: string; ext: string }[]
  accept: string[]
  tables: Brief[]
  board: BoardItem[]
  conditions: { kinds: Record<Kind, string[]>; words: Record<string, string> }
  aggs: [string, string][]
}

export interface BoardItem {
  id?: string
  dataset: string
  kind: 'chart' | 'kpi'
  type: string
  params: Params
  title: string
}

export interface Issue {
  id: string
  level: 'high' | 'medium' | 'low'
  title: string
  detail: string
  column: string | null
  count: number
  safe: boolean
  fix: { op: string; params: Params; label: string }
}

export interface Health {
  score: number
  issues: Issue[]
  parts: { label: string; value: number }[]
}

export interface Sheet {
  title?: string
  columns: { name: string; kind: Kind }[]
  rows: any[][]
  total: number
}

export interface Choose {
  token: string
  name: string
  label: string
  choices: string[]
}
