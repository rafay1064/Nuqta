import type { Column, FieldSpec, Kind, Params } from '../types'

export const fits = (f: FieldSpec, c: Column) => (!f.kinds || f.kinds.includes(c.kind)) && (!f.only_missing || c.missing > 0)

/** Is this field needed, given what is filled in above it? */
export function visible(f: FieldSpec, v: Params, cols: Column[]): boolean {
  if (f.only_if_date && cols.find((c) => c.name === v[f.only_if_date!])?.kind !== 'date') return false
  if (!f.show) return true
  return Object.entries(f.show).every(([name, allowed]) => (allowed.includes('*') ? hasValue(v[name]) : allowed.includes(v[name] ?? false)))
}
const hasValue = (x: any) => (Array.isArray(x) ? x.length > 0 : x !== undefined && x !== null && x !== '' && x !== false)

/** Kinds of the columns another field points at. */
export function kindsOf(name: string | undefined, v: Params, cols: Column[]): Kind[] {
  const picked = name ? [v[name]].flat() : []
  return [...new Set(cols.filter((c) => picked.includes(c.name)).map((c) => c.kind))]
}

export function choicesFor(f: FieldSpec, v: Params, cols: Column[]) {
  const kinds = kindsOf(f.of, v, cols)
  return (f.options ?? []).filter((o) => !o.kinds || kinds.every((k) => o.kinds!.includes(k)))
}

/**
 * The form as it first appears. `preset` wins; a column given as `_column` goes into the first field that takes it.
 * With `guess`, required columns are filled with the first ones that fit, so a chart appears at once.
 */
export function initial(fields: FieldSpec[], cols: Column[], preset: Params = {}, guess = false): Params {
  const v: Params = {}
  const used = new Set<string>()
  let given: string | undefined = preset._column
  for (const f of fields) {
    if (f.name in preset) {
      v[f.name] = preset[f.name]
      ;[preset[f.name]].flat().forEach((c) => typeof c === 'string' && used.add(c))
      continue
    }
    const able = cols.filter((c) => fits(f, c))
    if (guess && f.type === 'column') able.sort((a, b) => rank(f, a) - rank(f, b))
    const mine = given && able.some((c) => c.name === given) ? given : undefined
    if (f.type === 'column') {
      v[f.name] = ''
      if (mine) {
        v[f.name] = mine
        given = undefined
      } else if (guess && !f.optional) v[f.name] = able.find((c) => !used.has(c.name) && !looksLikeId(c))?.name ?? able.find((c) => !used.has(c.name))?.name ?? able[0]?.name ?? ''
      if (v[f.name]) used.add(v[f.name])
    } else if (f.type === 'columns') {
      const names = (list: Column[]) => list.map((c) => c.name)
      if (mine) {
        v[f.name] = [mine]
        given = undefined
      } else if (f.default === 'all') {
        // A first guess leaves order numbers and codes out: their average means nothing.
        const real = guess ? able.filter((c) => !looksLikeId(c)) : able
        v[f.name] = names(real.length ? real : able)
      }
      else if (f.default === 'missing') v[f.name] = names(able.filter((c) => c.missing))
      else if (f.default === 'missing_same') v[f.name] = names(able.filter((c) => c.kind === (able.find((x) => x.kind === 'number') ?? able[0])?.kind))
      else if (f.default === 'first4') v[f.name] = names(able.filter((c) => !looksLikeId(c)).slice(0, 4))
      else if (guess && !f.optional) v[f.name] = names(able.filter((c) => !used.has(c.name) && !looksLikeId(c)).slice(0, 2))
      else v[f.name] = []
    } else if (f.type === 'flag') v[f.name] = f.default ?? false
    else if (['multi', 'datasets', 'aggs', 'joinkeys'].includes(f.type)) v[f.name] = f.default ?? (f.type === 'joinkeys' ? [{ left: '', right: '' }] : [])
    else if (f.type === 'conditions') v[f.name] = [{ column: given ?? '', op: 'eq', value: '' }]
    else if (f.type === 'sorts') v[f.name] = [{ column: given ?? '', desc: false }]
    else if (f.type === 'pairs') v[f.name] = [{ from: f.left_columns && given ? given : '', to: '' }]
    else v[f.name] = f.default ?? ''
  }
  return fixChoices(fields, v, cols)
}

/** For a first guess: the kind the field names first, and categories that are not too long to draw. */
const rank = (f: FieldSpec, c: Column) => (f.kinds ? f.kinds.indexOf(c.kind) : (c.kind === 'text' || c.kind === 'bool') && c.unique > 1 && c.unique <= 30 ? 0 : 1) + (c.unique < 2 ? 5 : 0)

export const looksLikeId = (c: Column) => /(^|[\s_])(id|no|code|phone|zip)$/i.test(c.name) || c.name.toLowerCase() === 'index'

/** Keep choices valid when the columns they depend on change. */
export function fixChoices(fields: FieldSpec[], v: Params, cols: Column[]): Params {
  let out = v
  for (const f of fields) {
    if (f.type !== 'choice' || !f.of) continue
    const able = choicesFor(f, out, cols)
    if (able.length && !able.some((o) => o.value === out[f.name])) out = { ...out, [f.name]: able[0].value }
  }
  return out
}
