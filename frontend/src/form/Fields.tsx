import { ArrowDownAZ, ArrowRight, ArrowUpAZ, Plus, Search, Sparkles, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api'
import { short } from '../format'
import { KindIcon } from '../icons'
import { attempt, complain, putMeta, useApp } from '../store'
import type { Column, FieldSpec, Params } from '../types'
import { Combo, Slider, Switch, Tabs } from '../ui/controls'
import { choicesFor, fits, fixChoices, visible } from './logic'

interface Props {
  fields: FieldSpec[]
  value: Params
  onChange: (v: Params) => void
  cols: Column[]
  table: string
}

/** Draws any form the server describes. */
export function Fields({ fields, value, onChange, cols, table }: Props) {
  const put = (name: string, v: any) => onChange(fixChoices(fields, { ...value, [name]: v }, cols))
  return (
    <div className="fields">
      <AnimatePresence initial={false}>
        {fields.filter((f) => visible(f, value, cols)).map((f) => (
          <motion.div key={f.name} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto', transitionEnd: { overflow: 'visible' } }} exit={{ opacity: 0, height: 0, overflow: 'hidden' }} style={{ overflow: 'hidden' }} transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}>
            <Field f={f} v={value[f.name]} all={value} put={(x) => put(f.name, x)} cols={cols} table={table} />
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}

function Shell({ f, children, group }: { f: FieldSpec; children: ReactNode; group?: boolean }) {
  return (
    <div className="field" role={group ? 'group' : undefined} aria-label={group ? f.label : undefined}>
      <div className="field-label">{f.label}{f.optional && <i>optional</i>}</div>
      {children}
      {f.help && <p className="field-help">{f.help}</p>}
    </div>
  )
}

const columnPicks = (cols: Column[]) => cols.map((c) => ({ value: c.name, label: c.name, icon: <KindIcon kind={c.kind} />, hint: c.missing ? `${c.missing.toLocaleString()} missing` : undefined }))

function Field({ f, v, all, put, cols, table }: { f: FieldSpec; v: any; all: Params; put: (x: any) => void; cols: Column[]; table: string }) {
  const id = useId()
  const palettes = useApp((s) => s.boot?.palettes)
  const able = useMemo(() => cols.filter((c) => fits(f, c)), [cols, f])

  switch (f.type) {
    case 'column':
      return <Shell f={f}><Combo label={f.label} value={v ?? ''} options={columnPicks(able)} onChange={put} optional={f.optional} placeholder={able.length ? (f.optional ? 'None' : 'Choose a column') : 'No column fits'} /></Shell>
    case 'columns':
      return <Shell f={f} group><ColumnList able={able} value={v ?? []} put={put} ordered={f.ordered} none={f.only_missing ? 'No column has gaps.' : 'No column fits this.'} /></Shell>
    case 'flag':
      return <Switch label={f.label} help={f.help} checked={!!v} onChange={put} />
    case 'slider':
      return <Shell f={f}><Slider label={f.label} value={Number(v ?? f.default ?? f.min)} min={f.min!} max={f.max!} step={f.step ?? 1} unit={f.unit} onChange={put} /></Shell>
    case 'number':
    case 'text':
      return (
        <div className="field">
          <label className="field-label" htmlFor={id}>{f.label}{f.optional && <i>optional</i>}</label>
          <input id={id} className="input" inputMode={f.type === 'number' ? 'decimal' : undefined} value={v ?? ''} placeholder={f.placeholder} autoComplete="off" spellCheck={false}
            onChange={(e) => put(e.target.value)}
            onKeyDown={(e) => {
              const n = Number(v === '' ? (f.default ?? 0) : v)
              if (f.type !== 'number' || Number.isNaN(n) || !['ArrowUp', 'ArrowDown'].includes(e.key)) return
              e.preventDefault()
              put(Math.min(f.max ?? Infinity, Math.max(f.min ?? -Infinity, n + (e.key === 'ArrowUp' ? 1 : -1))))
            }} />
          {f.help && <p className="field-help">{f.help}</p>}
        </div>
      )
    case 'value': {
      const picked = cols.find((c) => c.name === [all[f.of ?? '']].flat()[0])
      return <Shell f={f}><ValueInput column={picked} table={table} value={v ?? ''} onChange={put} label={f.label} placeholder={picked?.kind === 'number' ? f.placeholder : undefined} autoFocus /></Shell>
    }
    case 'choice': {
      const options = choicesFor(f, all, cols)
      if (f.style === 'palette')
        return (
          <Shell f={f} group>
            <div className="palettes" role="radiogroup" aria-label={f.label}>{options.map((o) => (
              <button key={o.value} type="button" role="radio" aria-checked={o.value === v} className="palette" onClick={() => put(o.value)}>
                <span className={`swatches sw-${o.value}`}>{(palettes?.[o.value] ?? []).slice(0, 5).map((c) => <i key={c} style={{ background: c }} />)}</span>{o.label}
              </button>
            ))}</div>
          </Shell>
        )
      if (f.style === 'cards') return <Shell f={f} group><Cards f={f} options={options} value={v} put={put} all={all} cols={cols} /></Shell>
      if (f.style === 'segment' && options.reduce((n, o) => n + o.label.length, 0) <= 36) return <Shell f={f}><Tabs label={f.label} value={v} options={options} onChange={put} /></Shell>
      return <Shell f={f}><Combo label={f.label} value={v} options={options} onChange={put} /></Shell>
    }
    case 'multi':
      return <Shell f={f} group><Chips options={f.options!.map((o) => ({ value: o.value, label: o.label }))} value={v ?? []} put={put} /></Shell>
    case 'formula':
      return (
        <div className="field">
          <label className="field-label" htmlFor={id}>{f.label}</label>
          <input id={id} className="input mono" value={v ?? ''} placeholder={f.placeholder} spellCheck={false} autoComplete="off" onChange={(e) => put(e.target.value)} />
          <div className="chips">{cols.map((c) => (
            <button type="button" className="chip" key={c.name} onClick={() => {
              const name = /^[A-Za-z_]\w*$/.test(c.name) ? c.name : `\`${c.name}\``
              put(`${v ?? ''}${v && !/[\s(]$/.test(v) ? ' ' : ''}${name}`)
              document.getElementById(id)?.focus()
            }}><KindIcon kind={c.kind} size={12} />{c.name}</button>
          ))}</div>
          {f.help && <p className="field-help">{f.help}</p>}
        </div>
      )
    case 'conditions':
      return <Shell f={f} group><Conditions rows={v ?? []} put={put} cols={cols} table={table} /></Shell>
    case 'sorts':
      return (
        <Shell f={f} group>
          <Rows rows={v ?? []} put={put} blank={{ column: '', desc: false }} add="Then by">{(r, edit) => (
            <>
              <Combo label="Column" value={r.column} options={columnPicks(cols)} onChange={(x) => edit({ column: x })} />
              <Tabs label="Direction" value={r.desc ? 'desc' : 'asc'} onChange={(x) => edit({ desc: x === 'desc' })} options={[{ value: 'asc', label: <ArrowUpAZ size={15} aria-label="Smallest first" />, hint: 'Smallest first' }, { value: 'desc', label: <ArrowDownAZ size={15} aria-label="Largest first" />, hint: 'Largest first' }]} />
            </>
          )}</Rows>
        </Shell>
      )
    case 'aggs':
      return <Shell f={f} group><Aggs rows={v ?? []} put={put} cols={cols} /></Shell>
    case 'pairs':
      return <Shell f={f} group><Pairs f={f} rows={v ?? []} put={put} cols={cols} table={table} of={f.of ? all[f.of] : undefined} /></Shell>
    case 'dataset':
      return <Shell f={f}><OtherTable value={v ?? ''} put={put} label={f.label} table={table} /></Shell>
    case 'datasets':
      return <Shell f={f} group><OtherTables value={v ?? []} put={put} table={table} /></Shell>
    case 'joinkeys':
      return <Shell f={f} group><JoinKeys rows={v ?? []} put={put} cols={cols} other={all[f.other!]} /></Shell>
    default:
      return null
  }
}

// --------------------------------------------------------------- column picker

function ColumnList({ able, value, put, ordered, none }: { able: Column[]; value: string[]; put: (v: string[]) => void; ordered?: boolean; none: string }) {
  const [find, setFind] = useState('')
  const on = new Set(value)
  if (!able.length) return <p className="field-none">{none}</p>
  const shown = able.filter((c) => c.name.toLowerCase().includes(find.toLowerCase()))
  const flip = (n: string) => put(on.has(n) ? value.filter((x) => x !== n) : ordered ? [...value, n] : able.filter((c) => on.has(c.name) || c.name === n).map((c) => c.name))
  return (
    <div className="picker">
      <div className="picker-bar">
        {able.length > 8 ? <label className="picker-find"><Search size={13} aria-hidden /><input aria-label="Find a column" placeholder="Find" value={find} onChange={(e) => setFind(e.target.value)} /></label> : <span className="soft">{value.length} of {able.length}</span>}
        <button type="button" className="link" onClick={() => put([...new Set([...value, ...shown.map((c) => c.name)])])}>All</button>
        <button type="button" className="link" onClick={() => put(find ? value.filter((x) => !shown.some((c) => c.name === x)) : [])}>None</button>
      </div>
      <div className="chips scroll">{shown.map((c) => (
        <button type="button" key={c.name} className="chip" aria-pressed={on.has(c.name)} onClick={() => flip(c.name)}>
          <KindIcon kind={c.kind} size={12} />{c.name}
          {ordered && on.has(c.name) ? <b>{value.indexOf(c.name) + 1}</b> : c.missing > 0 && <em>{c.missing.toLocaleString()}</em>}
        </button>
      ))}</div>
    </div>
  )
}

function Chips({ options, value, put }: { options: { value: string; label: string }[]; value: string[]; put: (v: string[]) => void }) {
  return <div className="chips">{options.map((o) => <button type="button" key={o.value} className="chip" aria-pressed={value.includes(o.value)} onClick={() => put(value.includes(o.value) ? value.filter((x) => x !== o.value) : options.filter((x) => value.includes(x.value) || x.value === o.value).map((x) => x.value))}>{o.label}</button>)}</div>
}

// ---------------------------------------------------------------------- cards

/** With one column picked, the card shows the actual value it would use. */
function known(method: string, c?: Column): string | undefined {
  const stat = { mean: 'mean', median: 'median', mode: 'mode', min: 'min', max: 'max' }[method]
  if (!c || !stat || c[stat] === undefined || c[stat] === null) return
  return typeof c[stat] === 'number' ? short(c[stat]) : typeof c[stat] === 'boolean' ? (c[stat] ? 'Yes' : 'No') : String(c[stat]).slice(0, 18)
}

function Cards({ f, options, value, put, all, cols }: { f: FieldSpec; options: NonNullable<FieldSpec['options']>; value: string; put: (v: string) => void; all: Params; cols: Column[] }) {
  const picked = f.of ? cols.filter((c) => [all[f.of!]].flat().includes(c.name)) : []
  return (
    <div className="cards" role="radiogroup" aria-label={f.label}>
      {options.map((o) => {
        const real = f.name === 'method' && picked.length === 1 ? known(o.value, picked[0]) : undefined
        return (
          <button key={o.value} type="button" role="radio" aria-checked={o.value === value} className="card" onClick={() => put(o.value)}>
            <span className="dot" aria-hidden /><b>{o.label}</b>{real ? <strong>{real}</strong> : o.hint && <small>{o.hint}</small>}
          </button>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------------- values

export function ValueInput({ column, table, value, onChange, label, placeholder, autoFocus }: { column?: Column; table: string; value: any; onChange: (v: string) => void; label: string; placeholder?: string; autoFocus?: boolean }) {
  const id = useId()
  const [seen, setSeen] = useState<string[]>([])
  const kind = column?.kind
  useEffect(() => {
    setSeen([])
    if (!column || kind !== 'text') return
    let on = true
    api(`tables/${table}/values`, { column: column.name }).then((r) => on && setSeen(r.values.slice(0, 60).map((x: any) => x.value)), () => {})
    return () => void (on = false)
  }, [column?.name, kind, table])
  if (kind === 'bool') return <Tabs label={label} value={String(value)} onChange={onChange} options={[{ value: 'true', label: 'Yes' }, { value: 'false', label: 'No' }]} />
  return (
    <>
      <input className="input" aria-label={label} type={kind === 'date' ? 'date' : 'text'} inputMode={kind === 'number' ? 'decimal' : undefined} value={value ?? ''} placeholder={placeholder ?? (kind === 'number' ? '0' : 'Type a value')} list={seen.length ? id : undefined} autoComplete="off" autoFocus={autoFocus} onChange={(e) => onChange(e.target.value)} />
      {seen.length > 0 && <datalist id={id}>{seen.map((s) => <option key={s} value={s} />)}</datalist>}
    </>
  )
}

// ----------------------------------------------------------------- repeat rows

function Rows<T extends object>({ rows, put, blank, add, children, min = 1 }: { rows: T[]; put: (r: T[]) => void; blank: T; add: string; children: (r: T, edit: (p: Partial<T>) => void) => ReactNode; min?: number }) {
  return (
    <div className="rows">
      {rows.map((r, i) => (
        <div className="row" key={i}>
          {children(r, (p) => put(rows.map((x, j) => (j === i ? { ...x, ...p } : x))))}
          {rows.length > min && <button type="button" className="icon-btn small" aria-label="Remove this line" onClick={() => put(rows.filter((_, j) => j !== i))}><X size={14} /></button>}
        </div>
      ))}
      <button type="button" className="btn btn-quiet btn-small" onClick={() => put([...rows, { ...blank }])}><Plus size={14} />{add}</button>
    </div>
  )
}

function Conditions({ rows, put, cols, table }: { rows: any[]; put: (v: any[]) => void; cols: Column[]; table: string }) {
  const rules = useApp((s) => s.boot!.conditions)
  return (
    <Rows rows={rows} put={put} blank={{ column: '', op: 'eq', value: '' }} add="Add a condition">{(r, edit) => {
      const c = cols.find((x) => x.name === r.column)
      const ops = rules.kinds[c?.kind ?? 'text']
      const bare = r.op === 'missing' || r.op === 'present'
      return (
        <div className="condition">
          <Combo label="Column" value={r.column} options={columnPicks(cols)} placeholder="Column" onChange={(x) => {
            const next = cols.find((k) => k.name === x)
            const able = rules.kinds[next?.kind ?? 'text']
            edit({ column: x, op: able.includes(r.op) ? r.op : able[0], value: next?.kind === 'bool' ? 'true' : next?.kind === c?.kind ? r.value : '' })
          }} />
          <Combo label="Test" value={r.op} options={ops.map((o) => ({ value: o, label: rules.words[o] }))} onChange={(x) => edit({ op: x })} />
          {!bare && <ValueInput label="Value" column={['in', 'not_in', 'contains', 'not_contains', 'regex'].includes(r.op) && c ? { ...c, kind: 'text', name: c.kind === 'text' && !['in', 'not_in'].includes(r.op) ? c.name : '' } as Column : c} table={table} value={r.value} onChange={(x) => edit({ value: x })} placeholder={['in', 'not_in'].includes(r.op) ? 'One, two, three' : undefined} />}
          {r.op === 'between' && <ValueInput label="And" column={c} table={table} value={r.value2} onChange={(x) => edit({ value2: x })} placeholder="and" />}
        </div>
      )
    }}</Rows>
  )
}

function Aggs({ rows, put, cols }: { rows: any[]; put: (v: any[]) => void; cols: Column[] }) {
  const aggs = useApp((s) => s.boot!.aggs)
  const any = ['min', 'max', 'count', 'nunique', 'first', 'last']
  return (
    <Rows rows={rows} put={put} min={0} blank={{ column: '', how: 'sum', name: '' }} add={rows.length ? 'Add another' : 'Add a calculation'}>{(r, edit) => {
      const kind = cols.find((c) => c.name === r.column)?.kind
      const able = aggs.filter(([k]) => !kind || kind === 'number' || any.includes(k) || (kind === 'bool' && ['sum', 'mean'].includes(k)))
      return (
        <>
          <Combo label="How" value={r.how} options={able.map(([value, label]) => ({ value, label }))} onChange={(x) => edit({ how: x })} />
          <Combo label="Column" value={r.column} placeholder="of column" options={columnPicks(cols)} onChange={(x) => {
            const k = cols.find((c) => c.name === x)?.kind
            edit({ column: x, how: k !== 'number' && !any.includes(r.how) ? 'count' : r.how })
          }} />
        </>
      )
    }}</Rows>
  )
}

function Pairs({ f, rows, put, cols, table, of }: { f: FieldSpec; rows: any[]; put: (v: any[]) => void; cols: Column[]; table: string; of?: string }) {
  const [values, setValues] = useState<{ value: string; count: number }[]>([])
  useEffect(() => {
    setValues([])
    if (!of) return
    let on = true
    api(`tables/${table}/values`, { column: of }).then((r) => on && setValues(r.values), () => {})
    return () => void (on = false)
  }, [of, table])
  const picks = f.left_columns ? columnPicks(cols) : values.map((v) => ({ value: v.value, label: v.value, hint: v.count.toLocaleString() }))
  const similar = async () => {
    const r = await attempt(() => api(`tables/${table}/similar`, { column: of }))
    if (!r) return
    if (r.pairs.length) put(r.pairs)
    else complain(new Error('No spellings look alike in this column.'))
  }
  return (
    <>
      {of && (
        <div className="row-tools">
          <button type="button" className="btn btn-quiet btn-small" onClick={similar}><Sparkles size={14} />Find similar spellings</button>
          {values.length > 0 && values.length <= 60 && <button type="button" className="btn btn-quiet btn-small" onClick={() => put(values.map((x) => ({ from: x.value, to: x.value })))}>List all {values.length} values</button>}
        </div>
      )}
      <Rows rows={rows} put={put} blank={{ from: '', to: '' }} add="Add a line">{(r, edit) => (
        <>
          <Combo label={f.left!} value={r.from} options={picks} free={!f.left_columns} placeholder={f.left} onChange={(x) => edit({ from: x, ...(f.left_columns && !r.to ? { to: x } : {}) })} />
          <ArrowRight size={14} className="soft" aria-hidden />
          <input className="input" aria-label={f.right} placeholder={f.right} value={r.to} onChange={(e) => edit({ to: e.target.value })} />
        </>
      )}</Rows>
    </>
  )
}

// ---------------------------------------------------------------- other tables

function useOthers(table: string) {
  const tables = useApp((s) => s.tables)
  return tables.filter((t) => t.id !== table)
}
const NEED = 'Open the second table first, with the plus button at the top.'

function OtherTable({ value, put, label, table }: { value: string; put: (v: string) => void; label: string; table: string }) {
  const others = useOthers(table)
  if (!others.length) return <p className="field-none">{NEED}</p>
  return <Combo label={label} value={value} placeholder="Choose a table" options={others.map((t) => ({ value: t.var, label: t.name }))} onChange={put} />
}
function OtherTables({ value, put, table }: { value: string[]; put: (v: string[]) => void; table: string }) {
  const others = useOthers(table)
  if (!others.length) return <p className="field-none">{NEED}</p>
  return <Chips options={others.map((t) => ({ value: t.var, label: t.name }))} value={value} put={put} />
}

function JoinKeys({ rows, put, cols, other }: { rows: any[]; put: (v: any[]) => void; cols: Column[]; other?: string }) {
  const id = useApp((s) => s.tables.find((t) => t.var === other)?.id)
  const right = useApp((s) => (id ? s.meta[id]?.columns : undefined))
  useEffect(() => {
    if (id && !right) void attempt(async () => putMeta(await api(`tables/${id}`)))
  }, [id, right])
  useEffect(() => {
    // A column with the same name in both tables is almost always the key.
    if (!right || rows.some((r) => r.left || r.right)) return
    const plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '')
    const same = cols.map((c) => [c.name, right.find((r) => plain(r.name) === plain(c.name))?.name] as const).find(([, r]) => r)
    if (same) put([{ left: same[0], right: same[1] }])
  }, [right]) // eslint-disable-line
  if (!other || !right) return <p className="field-none">Choose the other table first.</p>
  return (
    <Rows rows={rows} put={put} blank={{ left: '', right: '' }} add="Match on one more column">{(r, edit) => (
      <>
        <Combo label="In this table" placeholder="This table" value={r.left} options={columnPicks(cols)} onChange={(x) => edit({ left: x })} />
        <span className="soft" aria-hidden>=</span>
        <Combo label="In the other table" placeholder="Other table" value={r.right} options={columnPicks(right)} onChange={(x) => edit({ right: x })} />
      </>
    )}</Rows>
  )
}
