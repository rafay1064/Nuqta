import type { ReactCodeMirrorRef } from '@uiw/react-codemirror'
import { BookOpen, ChevronDown, ChevronRight, Clock3, Download, Table2 } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, download } from '../api'
import { num, plural } from '../format'
import { KindIcon } from '../icons'
import { attempt, focus, goto, putMeta, say, set, took, useApp } from '../store'
import type { Column, Meta, Sheet } from '../types'
import { ProgressButton, shake } from '../ui/buttons'
import { Menu, MenuItem, MenuLabel } from '../ui/controls'
import { Bone, DataTable, Fault } from '../ui/feedback'
import { Editor } from './Editor'

const q = (n: string) => (/^[a-z_][a-z0-9_]*$/i.test(n) ? n : `"${n.replaceAll('"', '""')}"`)

/** Ready-made queries written with the names in the open table. */
function recipes(m: Meta): { title: string; note: string; sql: string }[] {
  const of = (k: string) => m.columns.filter((c) => c.kind === k)
  const n = of('number').find((c) => !/(^|[\s_])(id|no)$/i.test(c.name)) ?? of('number')[0]
  const cats = of('text').filter((c) => c.unique > 1 && c.unique < 60)
  const g = cats[0] ?? m.columns[0]
  const d = of('date')[0]
  const gap = m.columns.find((c) => c.missing)
  const t = m.var
  const out = [
    { title: 'Look at the first rows', note: 'SELECT', sql: `SELECT *\nFROM ${t}\nLIMIT 100` },
    { title: 'Count rows in each group', note: 'GROUP BY', sql: `SELECT ${q(g.name)}, count(*) AS row_count\nFROM ${t}\nGROUP BY ${q(g.name)}\nORDER BY row_count DESC` },
  ]
  if (n) out.push(
    { title: 'Total and average for each group', note: 'sum, avg', sql: `SELECT ${q(g.name)},\n       sum(${q(n.name)}) AS total,\n       round(avg(${q(n.name)}), 2) AS average\nFROM ${t}\nGROUP BY ${q(g.name)}\nORDER BY total DESC` },
    { title: 'Keep only some rows', note: 'WHERE', sql: `SELECT *\nFROM ${t}\nWHERE ${q(n.name)} > ${Math.round(n.median ?? 0)}\nORDER BY ${q(n.name)} DESC` },
    { title: 'Top 3 inside each group', note: 'window', sql: `SELECT *\nFROM ${t}\nQUALIFY row_number() OVER (PARTITION BY ${q(g.name)} ORDER BY ${q(n.name)} DESC) <= 3` },
    { title: 'Label rows with a condition', note: 'CASE', sql: `SELECT *,\n       CASE WHEN ${q(n.name)} >= ${Math.round(n.q3 ?? 0)} THEN 'High'\n            WHEN ${q(n.name)} >= ${Math.round(n.q1 ?? 0)} THEN 'Middle'\n            ELSE 'Low' END AS level\nFROM ${t}` },
  )
  if (d) out.push({ title: 'Totals by month', note: 'date_trunc', sql: `SELECT date_trunc('month', ${q(d.name)}) AS month,\n       ${n ? `sum(${q(n.name)}) AS total` : 'count(*) AS row_count'}\nFROM ${t}\nGROUP BY month\nORDER BY month` })
  if (d && n) out.push({ title: 'Running total', note: 'window', sql: `SELECT ${q(d.name)}, ${q(n.name)},\n       sum(${q(n.name)}) OVER (ORDER BY ${q(d.name)} ROWS UNBOUNDED PRECEDING) AS running_total\nFROM ${t}\nORDER BY ${q(d.name)}` })
  if (gap) out.push({ title: 'Fill gaps in the table', note: 'changes data', sql: `UPDATE ${t}\nSET ${q(gap.name)} = ${gap.kind === 'number' ? '300' : gap.kind === 'date' ? `DATE '2025-01-01'` : gap.kind === 'bool' ? 'false' : `'Unknown'`}\nWHERE ${q(gap.name)} IS NULL` })
  return out
}

const HISTORY = 'nuqta-sql'
const past = (): string[] => {
  try {
    return JSON.parse(localStorage.getItem(HISTORY) ?? '[]')
  } catch {
    return []
  }
}
const drafts: { sql?: string } = {}

export function Sql({ meta }: { meta: Meta }) {
  const tables = useApp((s) => s.tables)
  const metas = useApp((s) => s.meta)
  const [query, setQuery] = useState(() => drafts.sql ?? recipes(meta)[1].sql)
  const [out, setOut] = useState<(Sheet & { ms: number }) | null>(null)
  const [fault, setFault] = useState('')
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState<string>(meta.id)
  const [name, setName] = useState('')
  const [history, setHistory] = useState(past)
  const editor = useRef<ReactCodeMirrorRef>(null)
  const box = useRef<HTMLDivElement>(null)
  drafts.sql = query

  useEffect(() => {
    for (const t of tables) if (!metas[t.id]) void attempt(async () => putMeta(await api(`tables/${t.id}`)))
  }, [tables]) // eslint-disable-line
  const schema = useMemo(() => Object.fromEntries(tables.map((t) => [t.var, metas[t.id]?.columns.map((c) => c.name) ?? []])), [tables, metas])

  const run = async () => {
    if (busy) return false
    setBusy(true)
    setFault('')
    try {
      const r = await api('sql', { query })
      const next = [query, ...history.filter((h) => h !== query)].slice(0, 20)
      setHistory(next)
      localStorage.setItem(HISTORY, JSON.stringify(next))
      if (r.changed) {
        putMeta(r.table)
        setOut(null)
        say(r.say, () => void goto(r.table.cursor - 1, r.changed))
      } else setOut(r)
    } catch (e) {
      setFault((e as Error).message)
      shake(box.current)
      throw e
    } finally {
      setBusy(false)
    }
  }
  const insert = (text: string) => {
    const v = editor.current?.view
    if (!v) return setQuery(`${query} ${text}`)
    v.dispatch(v.state.replaceSelection(text))
    v.focus()
  }
  const keep = async () => {
    await took(await api('sql/save', { query, name: name.trim() || 'Query result' }))
    setName('')
  }

  return (
    <div className="split sql">
      <aside className="tools" aria-label="Tables">
        <h3>Tables</h3>
        {tables.map((t) => {
          const cols: Column[] = metas[t.id]?.columns ?? []
          return (
            <div key={t.id} className="schema">
              <div className="schema-name"><button type="button" className="icon-btn small" aria-label={`Columns of ${t.var}`} aria-expanded={open === t.id} onClick={() => setOpen(open === t.id ? '' : t.id)}><ChevronRight size={14} className="turn-right" /></button><button type="button" className="tool" title="Put the name in the query" onClick={() => insert(t.var)}><Table2 size={15} /><code>{t.var}</code></button></div>
              <AnimatePresence initial={false}>{open === t.id && <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} style={{ overflow: 'hidden' }}>{cols.map((c) => <button key={c.name} type="button" className="schema-col" onClick={() => insert(q(c.name))}><KindIcon kind={c.kind} size={12} />{c.name}</button>)}</motion.div>}</AnimatePresence>
            </div>
          )
        })}
      </aside>
      <div className="stage">
        <div className="editor-box" ref={box}>
          <Editor ref={editor} lang="sql" label="SQL query" value={query} onChange={setQuery} onRun={() => void run().catch(() => {})} schema={schema} hint={`SELECT * FROM ${meta.var}`} />
          <div className="editor-bar">
            <Menu trigger={<button type="button" className="btn btn-quiet btn-small"><BookOpen size={14} />Ready queries<ChevronDown size={13} className="chevron" /></button>}>
              <MenuLabel>Written for {meta.name}</MenuLabel>
              {recipes(meta).map((r) => <MenuItem key={r.title} note={r.note} onSelect={() => setQuery(r.sql)}>{r.title}</MenuItem>)}
            </Menu>
            {history.length > 0 && <Menu width={420} trigger={<button type="button" className="btn btn-quiet btn-small"><Clock3 size={14} />Earlier</button>}>{history.map((h) => <MenuItem key={h} onSelect={() => setQuery(h)}><code>{h.replace(/\s+/g, ' ').slice(0, 90)}</code></MenuItem>)}</Menu>}
            <span className="grow" />
            <kbd>Ctrl Enter</kbd>
            <ProgressButton className="btn-small" onRun={run} busy="Running" done="Done">Run</ProgressButton>
          </div>
        </div>
        {fault && <Fault>{fault}</Fault>}
        {busy && !out && <div className="stack" aria-hidden>{[0, 1, 2, 3, 4].map((i) => <Bone key={i} h={26} />)}</div>}
        {out && (
          <motion.section className="result" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} key={out.ms + out.total}>
            <div className="result-bar">
              <span><b>{plural(out.total, 'row')}</b><span className="soft"> in {num(out.ms)} ms{out.total > out.rows.length && `, first ${out.rows.length.toLocaleString()} shown`}</span></span>
              <span className="grow" />
              <form onSubmit={(e) => { e.preventDefault(); void attempt(keep) }}><input className="input" aria-label="Name of the new table" placeholder="Query result" value={name} onChange={(e) => setName(e.target.value)} /><button type="submit" className="btn btn-quiet btn-small">Save as table</button></form>
              <Menu align="end" trigger={<button type="button" className="btn btn-quiet btn-small"><Download size={14} />Download</button>}>
                {['csv', 'xlsx'].map((f) => <MenuItem key={f} onSelect={() => attempt(async () => download(await api('sql/export', { query, format: f })))}>{f === 'csv' ? 'CSV file' : 'Excel file'}</MenuItem>)}
              </Menu>
            </div>
            <DataTable sheet={out} max={1000} />
          </motion.section>
        )}
        {!out && !busy && !fault && <p className="waiting">Results appear here. All open tables can be joined, and <b>UPDATE</b> or <b>DELETE</b> changes the table as a step you can undo. <button type="button" className="link" onClick={() => { void focus(meta.id); set({ view: 'table' }) }}>Back to the table</button></p>}
      </div>
    </div>
  )
}
