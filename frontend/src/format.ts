export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`

/** A number the way people write it: 1,234.5 */
export function num(v: any): string {
  if (typeof v !== 'number') return v === null || v === undefined ? '–' : String(v)
  if (Number.isInteger(v)) return v.toLocaleString('en-US')
  const a = Math.abs(v)
  return v.toLocaleString('en-US', { maximumFractionDigits: a >= 1000 ? 1 : a >= 1 ? 2 : 4 })
}

export function short(v: any): string {
  if (typeof v !== 'number') return num(v)
  return Math.abs(v) >= 1e5 ? new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 }).format(v) : num(v)
}

/** One grid cell. Numbers keep every digit that matters. */
export function cellText(v: any): string {
  if (v === null || v === undefined) return ''
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  if (typeof v === 'number') return Number.isInteger(v) ? String(v) : String(Number(v.toPrecision(10)))
  return String(v)
}

export const bytes = (n: number) => (n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`)

export const KIND_WORD: Record<string, string> = { number: 'Number', text: 'Text', date: 'Date', bool: 'Yes / no', duration: 'Duration' }

/** Search order for lists: every word must appear, and a match in the name beats one in its description. */
export function rank(value: string, search: string, keywords: string[] = []): number {
  const name = value.toLowerCase()
  const about = keywords.join(' ').toLowerCase()
  let score = 1
  for (const word of search.toLowerCase().split(/\s+/).filter(Boolean)) {
    const at = name.indexOf(word)
    if (at === 0) continue
    if (at > 0) score *= /[^\p{L}\p{N}]/u.test(name[at - 1]) ? 0.9 : 0.6
    else if (new RegExp(`(^|[^\\p{L}\\p{N}])${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`, 'u').test(about)) score *= 0.4
    else if (word.length > 2 && about.includes(word)) score *= 0.2
    else return 0
  }
  return score
}
