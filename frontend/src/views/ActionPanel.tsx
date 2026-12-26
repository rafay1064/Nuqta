import { ArrowLeft, ArrowRight, Code2 } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { cellText, num, plural } from '../format'
import { Fields } from '../form/Fields'
import { initial } from '../form/logic'
import { Icon, KindIcon } from '../icons'
import { apply, set, useApp, type OpenOp } from '../store'
import type { Kind, Meta, Params } from '../types'
import { ProgressButton } from '../ui/buttons'
import { Switch, useSettled } from '../ui/controls'
import { Bone, Fault, Handoff } from '../ui/feedback'

interface Preview {
  code: string
  title: string
  rows: [number, number]
  cols: [number, number]
  missing: [number, number]
  added: string[]
  removed: string[]
  retyped: { column: string; from: string; to: string }[]
  changed_cells: number
  sample: { columns: { name: string; kind: Kind; new: boolean }[]; rows: { v: any; old?: any; hit?: boolean; new?: boolean }[][]; row_numbers: number[] }
  hidden_cols: number
}

/** One guided action: the questions, what will change, and the button that does it. */
export function ActionPanel({ meta, op }: { meta: Meta; op: OpenOp }) {
  const spec = useApp((s) => s.boot!.ops.find((o) => o.id === op.id))!
  const [value, setValue] = useState<Params>(() => initial(spec.fields, meta.columns, op.preset))
  const [asNew, setAsNew] = useState(false)
  const [name, setName] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [hint, setHint] = useState('')
  const [tried, setTried] = useState('')
  const [code, setCode] = useState(false)
  const settled = useSettled(value, 260)
  const names = meta.columns.map((c) => c.name)

  // A column may disappear while the panel is open (undo, another action). Drop it from the form.
  useEffect(() => {
    setValue((v) => {
      const next = { ...v }
      let changed = false
      for (const f of spec.fields) {
        if (f.type === 'column' && v[f.name] && !names.includes(v[f.name])) (next[f.name] = ''), (changed = true)
        if (f.type === 'columns' && v[f.name]?.some((c: string) => !names.includes(c))) (next[f.name] = v[f.name].filter((c: string) => names.includes(c))), (changed = true)
      }
      return changed ? next : v
    })
  }, [names.join('\u0000')]) // eslint-disable-line

  useEffect(() => {
    const stop = new AbortController()
    api<Preview>(`tables/${meta.id}/preview`, { op: op.id, params: settled }, 'POST', stop.signal).then(
      (p) => {
        setPreview(p)
        setHint('')
        setTried('')
      },
      (e) => {
        if (e.name === 'AbortError') return
        setPreview(null)
        setHint(e.message)
        setTried('')
      },
    )
    return () => stop.abort()
  }, [settled, meta.id, meta.version, op.id])

  const run = async () => {
    try {
      await apply(op.id, value, asNew ? name.trim() || `${meta.name} ${spec.title.toLowerCase()}` : undefined)
      if (!asNew) set({ op: null, drawer: 'none' })
    } catch (e) {
      setTried((e as Error).message)
      throw e
    }
  }

  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => panel.current?.focus({ preventScroll: true }), [])
  return (
    <motion.section className="action" ref={panel} tabIndex={-1} aria-label={spec.title} initial={{ x: 28, opacity: 0 }} animate={{ x: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 460, damping: 36 }}>
      <header className="action-head">
        <button type="button" className="icon-btn" aria-label="Back" onClick={() => set({ op: null })}><ArrowLeft size={17} /></button>
        <div><h2><Icon name={spec.icon} size={17} />{spec.title}</h2><p>{spec.blurb}.</p></div>
      </header>
      <div className="action-body">
        <Fields fields={spec.fields} value={value} onChange={setValue} cols={meta.columns} table={meta.id} />
        {spec.new_table && (
          <div className="fields">
            <Switch label="Save as a separate table" help={asNew ? 'This table stays as it is.' : 'Off: the result replaces this table. You can undo it.'} checked={asNew} onChange={setAsNew} />
            {asNew && <input className="input" aria-label="Name of the new table" placeholder={`${meta.name} ${spec.title.toLowerCase()}`} value={name} onChange={(e) => setName(e.target.value)} />}
          </div>
        )}
        <Handoff ready={!!preview || !!hint} skeleton={<div className="stack"><Bone w="60%" /><Bone h={96} r={8} /></div>} className="effect">
          {preview ? <Effect p={preview} /> : <p className="field-none">{hint}</p>}
        </Handoff>
        {preview && (
          <div className="code-toggle">
            <button type="button" className="link" aria-expanded={code} onClick={() => setCode(!code)}><Code2 size={14} />{code ? 'Hide the pandas code' : 'Show the pandas code'}</button>
            <AnimatePresence initial={false}>{code && <motion.pre initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>{preview.code}</motion.pre>}</AnimatePresence>
          </div>
        )}
      </div>
      <footer className="action-foot">
        {tried && <Fault>{tried}</Fault>}
        <ProgressButton key={asNew ? 'new' : 'here'} className="wide" onRun={run} busy="Working" done="Done">{asNew ? 'Create table' : 'Apply'}</ProgressButton>
      </footer>
    </motion.section>
  )
}

function Effect({ p }: { p: Preview }) {
  const facts = useMemo(() => {
    const out: React.ReactNode[] = []
    const [r0, r1] = p.rows
    if (r0 !== r1) out.push(<>{plural(Math.abs(r0 - r1), 'row')} {r1 < r0 ? 'removed' : 'added'}, <b>{r1.toLocaleString()}</b> {r1 < r0 ? 'left' : 'in total'}</>)
    if (p.changed_cells) out.push(<><b>{p.changed_cells.toLocaleString()}</b> {p.changed_cells === 1 ? 'cell changes' : 'cells change'}</>)
    if (p.missing[0] !== p.missing[1] && r0 === r1) out.push(<>Missing cells go from {num(p.missing[0])} to <b>{num(p.missing[1])}</b></>)
    if (p.added.length) out.push(<>New {p.added.length === 1 ? 'column' : 'columns'}: <b>{p.added.slice(0, 4).join(', ')}</b>{p.added.length > 4 && ` and ${p.added.length - 4} more`}</>)
    if (p.removed.length) out.push(<>Removed: <b>{p.removed.slice(0, 4).join(', ')}</b>{p.removed.length > 4 && ` and ${p.removed.length - 4} more`}</>)
    for (const t of p.retyped) out.push(<><b>{t.column}</b> turns from {t.from} into {t.to === 'bool' ? 'yes/no' : t.to}</>)
    return out
  }, [p])
  // What changes comes first, so it is in view without scrolling sideways.
  const order = useMemo(() => {
    const touched = (j: number) => p.sample.columns[j].new || p.sample.rows.some((r) => r[j].hit)
    return p.sample.columns.map((_, j) => j).sort((a, b) => Number(touched(b)) - Number(touched(a)))
  }, [p])
  return (
    <div className="stack">
      <h3>What will change</h3>
      {facts.length ? <ul className="facts">{facts.map((f, i) => <li key={i}>{f}</li>)}</ul> : <p className="field-none">Nothing changes with these settings{p.rows[1] > 1 ? ', apart from the order of rows or columns at most' : ''}.</p>}
      {p.sample.rows.length > 0 && (
        <div className="sheet small" tabIndex={0} role="region" aria-label="Example rows">
          <table>
            <thead><tr><th className="no" />{order.map((j) => p.sample.columns[j]).map((c) => <th key={c.name} data-new={c.new}><span><KindIcon kind={c.kind} size={11} />{c.name}</span></th>)}</tr></thead>
            <tbody>{p.sample.rows.slice(0, 6).map((r, i) => (
              <tr key={i}><td className="no">{p.sample.row_numbers[i]}</td>{order.map((j) => [j, r[j]] as const).map(([j, x]) => (
                <td key={j} data-new={x.new} data-hit={x.hit}>
                  {x.hit && <s>{x.old === null ? 'missing' : cellText(x.old).trim() === cellText(x.v) ? cellText(x.old).replaceAll(' ', '·') : cellText(x.old)}</s>}{x.hit && <ArrowRight size={11} aria-label="becomes" />}
                  {x.v === null ? <span className="gap">missing</span> : <span>{cellText(x.v)}</span>}
                </td>
              ))}</tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </div>
  )
}
