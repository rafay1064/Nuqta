import { ArrowRight, Code2 } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Fields } from '../form/Fields'
import { initial, visible } from '../form/logic'
import { Icon } from '../icons'
import { openChart, openOp, openStudy, set, useApp } from '../store'
import type { Meta, OpSpec, Params, Sheet } from '../types'
import { CopyButton, ProgressButton } from '../ui/buttons'
import { Bone, DataTable, Fault } from '../ui/feedback'

interface Found { says: string[]; tables: Sheet[]; images: string[]; note: string; code: string; chart?: { type: string; params: Params }; action?: { op: string; params: Params; label: string } }

export function Studies({ meta }: { meta: Meta }) {
  const list = useApp((s) => s.boot!.studies)
  const study = useApp((s) => s.study)
  const spec = list.find((x) => x.id === study?.id)
  return (
    <div className="split studies">
      <aside className="tools" aria-label="Questions">
        {[...new Set(list.map((s) => s.group))].map((g) => (
          <section key={g}><h3>{g}</h3>{list.filter((s) => s.group === g).map((s) => <button key={s.id} type="button" className="tool" aria-current={spec?.id === s.id || undefined} title={s.blurb} onClick={() => openStudy(s.id)}><Icon name={s.icon} />{s.title}</button>)}</section>
        ))}
      </aside>
      {spec && study ? <Study key={study.key} meta={meta} spec={spec} /> : (
        <div className="stage scroll">
          <div className="stage-head"><h2>What do you want to know?</h2><p className="soft">Choose a question. The answer comes in plain words, with the numbers and the code behind it.</p></div>
          <ul className="questions">{list.map((s, i) => (
            <motion.li key={s.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.025, duration: 0.24 }}><button type="button" onClick={() => openStudy(s.id)}><Icon name={s.icon} size={19} /><span><b>{s.title}</b><small>{s.blurb}</small></span><ArrowRight size={16} className="go" aria-hidden /></button></motion.li>
          ))}</ul>
        </div>
      )}
    </div>
  )
}

function Study({ meta, spec }: { meta: Meta; spec: OpSpec }) {
  const column = useApp((s) => s.column)
  const [value, setValue] = useState<Params>(() => initial(spec.fields, meta.columns, column ? { _column: column } : {}, true))
  const [out, setOut] = useState<Found | null>(null)
  const [busy, setBusy] = useState(false)
  const [fault, setFault] = useState('')
  const [code, setCode] = useState(false)

  const run = async () => {
    setBusy(true)
    setFault('')
    try {
      setOut(await api<Found>(`tables/${meta.id}/study`, { id: spec.id, params: value }))
    } catch (e) {
      setOut(null)
      setFault((e as Error).message)
      throw e
    } finally {
      setBusy(false)
    }
  }
  // Answer at once when the first guess at the columns is complete, and again when the table changes.
  const ready = spec.fields.every((f) => f.optional || !visible(f, value, meta.columns) || (Array.isArray(value[f.name]) ? value[f.name].length > 0 : value[f.name] !== undefined && value[f.name] !== null && value[f.name] !== ''))
  useEffect(() => {
    if (ready) void run().catch(() => {})
    else setOut(null)
  }, [meta.version])

  return (
    <>
      <div className="stage scroll">
        <div className="stage-head"><h2>{spec.title}</h2><p className="soft">{spec.blurb}</p></div>
        {fault && <Fault>{fault}</Fault>}
        {!out && !busy && !fault && <p className="waiting">Check the columns on the right, then press <b>Get the answer</b>.</p>}
        {busy && <div className="stack" aria-hidden><Bone w="72%" h={20} /><Bone w="54%" h={20} /><Bone h={220} r={10} /></div>}
        {out && !busy && (
          <motion.div className="answer" initial="off" animate="on" variants={{ on: { transition: { staggerChildren: 0.06 } } }}>
            {out.says.map((s, i) => <motion.p key={i} className={i ? 'say' : 'say lead'} variants={{ off: { opacity: 0, y: 10 }, on: { opacity: 1, y: 0 } }}>{s}</motion.p>)}
            {out.note && <p className="soft note">{out.note}</p>}
            {out.action && <button type="button" className="btn btn-gold" onClick={() => openOp(out.action!.op, out.action!.params)}>{out.action.label}<ArrowRight size={14} /></button>}
            {out.images.map((src, i) => <motion.figure key={i} variants={{ off: { opacity: 0, y: 14 }, on: { opacity: 1, y: 0 } }}><img src={`data:image/png;base64,${src}`} alt={`${spec.title}, chart`} />{out.chart && i === out.images.length - 1 && <button type="button" className="btn btn-quiet btn-small" onClick={() => openChart(out.chart!.type, out.chart!.params)}>Edit this chart</button>}</motion.figure>)}
            {out.tables.map((t, i) => <section key={i}><h3>{t.title}</h3><DataTable sheet={t} /></section>)}
            <div className="code-toggle">
              <div className="between"><button type="button" className="link" aria-expanded={code} onClick={() => setCode(!code)}><Code2 size={14} />{code ? 'Hide the code' : 'Show the code'}</button>{code && <CopyButton text={out.code} />}</div>
              <AnimatePresence initial={false}>{code && <motion.pre initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>{out.code}</motion.pre>}</AnimatePresence>
            </div>
          </motion.div>
        )}
      </div>
      <aside className="options" aria-label="Settings">
        <Fields fields={spec.fields} value={value} onChange={setValue} cols={meta.columns} table={meta.id} />
        <ProgressButton className="wide" onRun={run} busy="Working it out" done="Answered">Get the answer</ProgressButton>
        <button type="button" className="link" onClick={() => set({ study: null })}>All questions</button>
      </aside>
    </>
  )
}
