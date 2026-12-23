import { ArrowRight, Check, ChevronDown, FileDown, FileUp, RotateCcw, Settings2, Trash2 } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useRef, useState } from 'react'
import { api } from '../api'
import { KIND_WORD, num, plural, short } from '../format'
import { Icon, KindIcon } from '../icons'
import { attempt, goto, openChart, openOp, putMeta, replay, save, say, set, useApp } from '../store'
import type { Column, Health, Meta } from '../types'
import { HoldButton, ProgressButton } from '../ui/buttons'
import { Combo, Tabs, Tip } from '../ui/controls'
import { Bone, Gem, Handoff } from '../ui/feedback'
import { ActionPanel } from './ActionPanel'
import { Spark } from './Grid'

export function SidePanel({ meta }: { meta: Meta }) {
  const panel = useApp((s) => s.panel)
  const op = useApp((s) => s.op)
  if (op) return <ActionPanel key={op.key} meta={meta} op={op} />
  return (
    <section className="side" aria-label="Details">
      <Tabs label="Details" className="side-tabs" value={panel} onChange={(v) => set({ panel: v })} options={[{ value: 'health', label: 'Health' }, { value: 'column', label: 'Column' }, { value: 'steps', label: <>Steps{meta.cursor > 0 && <i className="count">{meta.cursor}</i>}</> }]} />
      <div className="side-body">{panel === 'health' ? <HealthPane meta={meta} /> : panel === 'column' ? <ColumnPane meta={meta} /> : <Steps meta={meta} />}</div>
    </section>
  )
}

// --------------------------------------------------------------------- health

function HealthPane({ meta }: { meta: Meta }) {
  const h = useApp((s) => s.health[meta.id]) as Health | undefined
  const safe = h?.issues.filter((i) => i.safe).length ?? 0

  const fixAll = async (report: (n: number) => void) => {
    const start = meta.cursor
    const done: string[] = []
    let left = safe
    for (let guard = 0; guard < 80; guard++) {
      const r = await api(`tables/${meta.id}/fix_next`, { done })
      if (!r.id) break
      done.push(r.id)
      left = r.left
      report(done.length / (done.length + left))
      putMeta(await api(`tables/${meta.id}`))
    }
    say(done.length ? `${plural(done.length, 'problem')} fixed. ${done.length === 1 ? 'It is' : 'Each one is'} listed under Steps.` : 'Nothing could be fixed without a decision.', done.length ? () => void goto(start, meta.id) : undefined)
  }

  return (
    <Handoff ready={!!h} skeleton={<div className="stack"><div className="health-top"><Bone w={104} h={104} r={16} /><div className="stack grow"><Bone w="80%" /><Bone w="60%" /><Bone w="70%" /></div></div><Bone h={40} r={8} />{[0, 1, 2, 3].map((i) => <Bone key={i} h={54} r={8} />)}</div>}>
      {h && (
        <>
          <div className="health-top">
            <Gem score={h.score} />
            <dl>{h.parts.map((p) => <div key={p.label}><dt>{p.label}</dt><dd>{num(p.value)}%</dd></div>)}</dl>
          </div>
          {safe > 0 && <ProgressButton className="wide" tone="gold" onRun={fixAll} busy="Fixing" done="Fixed">Fix {plural(safe, 'safe problem')}</ProgressButton>}
          {safe > 0 && <p className="field-help">Safe fixes never guess a value: copies, spaces, spellings and types. Filling gaps stays your decision.</p>}
          {h.issues.length === 0 && <div className="calm"><Check size={18} aria-hidden /><p><b>Nothing to fix.</b> Try a chart, or ask a question under Analysis.</p></div>}
          <ul className="issues">
            <AnimatePresence initial={false} mode="popLayout">
              {h.issues.map((i) => (
                <motion.li key={i.id} layout="position" className="issue" data-level={i.level} exit={{ opacity: 0, x: 30, transition: { duration: 0.18 } }} transition={{ type: 'spring', stiffness: 420, damping: 36 }}>
                  <div><b>{i.title}</b><p>{i.detail}</p></div>
                  <button type="button" className="btn btn-small btn-quiet" onClick={() => openOp(i.fix.op, i.fix.params)}>{i.fix.label}<ArrowRight size={13} aria-hidden /></button>
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </>
      )}
    </Handoff>
  )
}

// --------------------------------------------------------------------- column

function ColumnPane({ meta }: { meta: Meta }) {
  const name = useApp((s) => s.column)
  const ops = useApp((s) => s.boot!.ops)
  const c = meta.columns.find((x) => x.name === name)
  const picks = meta.columns.map((x) => ({ value: x.name, label: x.name, icon: <KindIcon kind={x.kind} /> }))
  const wanted: Record<string, string[]> = {
    number: ['fill_missing', 'outliers', 'change_type', 'math_columns', 'bin_numbers', 'round_numbers', 'transform_number', 'rank'],
    text: ['fill_missing', 'map_values', 'find_replace', 'trim_spaces', 'change_case', 'split_column', 'change_type', 'label_encode'],
    date: ['fill_missing', 'date_parts', 'by_period', 'date_gap', 'date_shift', 'change_type'], bool: ['fill_missing', 'map_values', 'change_type'], duration: ['change_type'],
  }
  return (
    <div className="stack">
      <Combo label="Column" value={c?.name ?? ''} options={picks} onChange={(v) => set({ column: v })} placeholder="Choose a column" />
      {c && (
        <motion.div key={c.name} className="stack" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22 }}>
          <Shape c={c} />
          <dl className="stats">{stats(c).map(([k, v]) => <div key={k}><dt>{k}</dt><dd title={String(v)}>{v}</dd></div>)}</dl>
          {c.kind !== 'number' && !!c.top?.length && <Top c={c} rows={meta.rows} />}
          <h3>Do something with it</h3>
          <div className="quick">
            {wanted[c.kind].filter((id) => id !== 'fill_missing' || c.missing).map((id) => {
              const o = ops.find((x) => x.id === id)!
              return <button key={id} type="button" className="tool" onClick={() => openOp(id, { _column: c.name })}><Icon name={o.icon} />{o.title}</button>
            })}
            <button type="button" className="tool" onClick={() => openChart(c.kind === 'number' ? 'hist' : c.kind === 'date' ? 'line' : 'bar', { x: c.name })}><Icon name="ChartSpline" />Chart it</button>
          </div>
        </motion.div>
      )}
      {!c && <p className="field-none">Click a column name in the table to see what is in it.</p>}
    </div>
  )
}

function Shape({ c }: { c: Column }) {
  if (c.kind === 'text' || c.spark.length < 2) return null
  return (
    <div className="shape">
      <Spark c={c} height={76} />
      <div><span>{c.kind === 'bool' ? `Yes ${num(c.true)}` : short(c.min)}</span><span>{c.kind === 'bool' ? `No ${num(c.false)}` : short(c.max)}</span></div>
    </div>
  )
}

function stats(c: Column): [string, string][] {
  const base: [string, string][] = [['Type', KIND_WORD[c.kind]], ['Missing', c.missing ? `${num(c.missing)} (${num(c.missing_pct)}%)` : 'None'], ['Different values', num(c.unique)]]
  if (c.kind === 'number') return [...base, ['Average', num(c.mean)], ['Median', num(c.median)], ['Smallest', num(c.min)], ['Largest', num(c.max)], ['Spread (std)', num(c.std)], ['Total', short(c.sum)], ['Outliers', num(c.outliers ?? 0)], ['Zeros', num(c.zeros)], ['Below zero', num(c.negatives)]]
  if (c.kind === 'date' && c.min) return [...base, ['First', c.min], ['Last', c.max], ['Covers', plural(c.days, 'day')]]
  if (c.kind === 'text' && c.longest !== undefined) return [...base, ['Length', c.shortest === c.longest ? plural(c.longest, 'letter') : `${num(c.shortest)} to ${num(c.longest)} letters`]]
  return base
}

function Top({ c, rows }: { c: Column; rows: number }) {
  const most = c.top![0].count
  return (
    <ul className="top">{c.top!.map((t) => (
      <li key={String(t.value)}><i style={{ transform: `scaleX(${t.count / most})` }} aria-hidden /><span>{t.value === true ? 'Yes' : t.value === false ? 'No' : String(t.value)}</span><em>{num(t.count)}<small>{((t.count / rows) * 100).toFixed(0)}%</small></em></li>
    ))}</ul>
  )
}

// ---------------------------------------------------------------------- steps

function Steps({ meta }: { meta: Meta }) {
  const [open, setOpen] = useState('')
  const file = useRef<HTMLInputElement>(null)
  const remove = (id: string) => attempt(async () => putMeta((await api(`tables/${meta.id}/steps/${id}`, undefined, 'DELETE')).table))
  return (
    <div className="stack">
      <ol className="steps">
        <li data-now={meta.cursor === 0}>
          <button type="button" className="step-go" onClick={() => goto(0)}><span className="dot" aria-hidden /><b>Opened {meta.source.shown}</b></button>
          {meta.source.origin === 'file' && <Tip text="Change how this file is read"><button type="button" className="icon-btn small" aria-label="Change how this file is read" onClick={() => set({ dialog: 'source' })}><Settings2 size={14} /></button></Tip>}
        </li>
        <AnimatePresence initial={false}>
          {meta.steps.map((s, i) => (
            <motion.li key={s.id} layout="position" data-now={meta.cursor === i + 1} data-off={i >= meta.cursor} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 24 }} transition={{ type: 'spring', stiffness: 420, damping: 34 }}>
              <button type="button" className="step-go" title="Go back to this moment" onClick={() => goto(i + 1)}><span className="dot" aria-hidden /><b>{s.title}</b><small>{s.rows.toLocaleString()} × {s.cols}</small></button>
              <button type="button" className="icon-btn small" aria-label={`Code of “${s.title}”`} aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? '' : s.id)}><ChevronDown size={14} className="turn" /></button>
              <button type="button" className="icon-btn small" aria-label={`Remove “${s.title}”`} onClick={() => remove(s.id)}><Trash2 size={13} /></button>
              <AnimatePresence initial={false}>{open === s.id && <motion.pre initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>{s.code}</motion.pre>}</AnimatePresence>
            </motion.li>
          ))}
        </AnimatePresence>
      </ol>
      {!meta.steps.length && <p className="field-none">Everything you do is listed here. Click a step to go back to it, or take one out of the middle.</p>}
      <div className="step-tools">
        {meta.cursor > 0 && <button type="button" className="btn btn-quiet btn-small" onClick={() => attempt(() => save('recipe'))}><FileDown size={14} />Save as recipe</button>}
        <button type="button" className="btn btn-quiet btn-small" title="Repeat saved steps on this table" onClick={() => file.current?.click()}><FileUp size={14} />Run a recipe</button>
        <input ref={file} type="file" accept=".json" hidden onChange={async (e) => {
          const f = e.target.files?.[0]
          e.target.value = ''
          if (!f) return
          await attempt(async () => {
            let recipe
            try {
              recipe = JSON.parse(await f.text())
            } catch {
              throw new Error('This is not a Nuqta recipe file.')
            }
            await replay(recipe)
          })
        }} />
        {meta.cursor > 0 && <HoldButton className="btn-small" onConfirm={() => goto(0)}><RotateCcw size={14} />Back to the original</HoldButton>}
      </div>
    </div>
  )
}
