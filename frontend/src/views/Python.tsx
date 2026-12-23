import { ChevronDown, Lightbulb, Square } from 'lucide-react'
import { motion } from 'motion/react'
import { useRef, useState } from 'react'
import { api } from '../api'
import { num } from '../format'
import { apply, attempt, useApp } from '../store'
import type { Meta, Sheet } from '../types'
import { ProgressButton, shake } from '../ui/buttons'
import { Menu, MenuItem } from '../ui/controls'
import { DataTable, Fault } from '../ui/feedback'
import { Editor } from './Editor'

interface Output { stdout: string; error: string | null; result: ({ type: 'table' } & Sheet) | { type: 'text'; text: string } | null; figures: string[]; changed: boolean; shape: [number, number]; ms: number }

function ideas(m: Meta) {
  const n = m.columns.filter((c) => c.kind === 'number')
  const g = m.columns.find((c) => c.kind === 'text' && c.unique < 60) ?? m.columns[0]
  const v = n.find((c) => !/id$/i.test(c.name)) ?? n[0]
  const r = JSON.stringify
  const out = [{ title: 'Describe every column', code: "df.describe(include='all').T" }, { title: 'Count missing values', code: 'df.isna().sum().sort_values(ascending=False)' }]
  if (v) out.push(
    { title: 'Average for each group', code: `df.groupby(${r(g.name)})[${r(v.name)}].agg(['count', 'mean', 'median'])` },
    { title: 'New column with numpy', code: `# A new column that is 1 where the value is above the average\ndf['above_average'] = np.where(df[${r(v.name)}] > df[${r(v.name)}].mean(), 1, 0)\ndf.head()` },
    { title: 'Draw with seaborn', code: `fig, ax = plt.subplots(figsize=(9, 5))\nsns.boxplot(data=df, x=${r(g.name)}, y=${r(v.name)}, ax=ax)\nax.set_title(${r(`${v.name} by ${g.name}`)})\nplt.show()` },
  )
  return out
}
const drafts: Record<string, string> = {}

export function Python({ meta }: { meta: Meta }) {
  const others = useApp((s) => s.tables).filter((t) => t.id !== meta.id)
  const [code, setCode] = useState(() => drafts[meta.id] ?? `# df is ${meta.name}. pd, np, plt and sns are ready to use.\ndf.head(10)`)
  const [out, setOut] = useState<Output | null>(null)
  const [ran, setRan] = useState('')
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  drafts[meta.id] = code

  const run = async () => {
    if (busy) return false
    setBusy(true)
    try {
      const r = await api<Output>(`tables/${meta.id}/python`, { code })
      setOut(r)
      setRan(code)
      if (r.error) throw new Error(r.error)
    } catch (e) {
      shake(box.current)
      if (!(e as Error).message.startsWith('Line')) setOut((o) => o ?? { stdout: '', error: (e as Error).message, result: null, figures: [], changed: false, shape: [0, 0], ms: 0 })
      throw e
    } finally {
      setBusy(false)
    }
  }
  const nothing = out && !out.error && !out.stdout && !out.result && !out.figures.length && !out.changed

  return (
    <div className="split python">
      <div className="stage">
        <div className="editor-box" ref={box}>
          <Editor lang="python" label="Python code" value={code} onChange={setCode} onRun={() => void run().catch(() => {})} />
          <div className="editor-bar">
            <Menu trigger={<button type="button" className="btn btn-quiet btn-small"><Lightbulb size={14} />Examples<ChevronDown size={13} className="chevron" /></button>}>{ideas(meta).map((i) => <MenuItem key={i.title} onSelect={() => setCode(i.code)}>{i.title}</MenuItem>)}</Menu>
            <span className="soft hide-small">{others.length ? <>Also here: {others.slice(0, 3).map((t) => t.var).join(', ')}</> : 'Your data stays as it is until you keep the change.'}</span>
            <span className="grow" />
            <kbd>Ctrl Enter</kbd>
            {busy && <button type="button" className="btn btn-quiet btn-small" onClick={() => attempt(() => api(`tables/${meta.id}/python/stop`, {}))}><Square size={12} />Stop</button>}
            <ProgressButton className="btn-small" onRun={run} busy="Running" done="Done">Run</ProgressButton>
          </div>
        </div>
        {!out && !busy && <p className="waiting">Results, printed text and figures appear here. Assign to <b>df</b> to change the table, then choose whether to keep it.</p>}
        {out && (
          <motion.section className="result" key={out.ms} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
            {out.changed && !out.error && ran === code && (
              <div className="keep"><p><b>Your code changed the table.</b> It would have {num(out.shape[0])} rows and {num(out.shape[1])} columns.</p><ProgressButton className="btn-small" tone="gold" onRun={() => attempt(async () => { await apply('python', { code: ran }); setOut({ ...out, changed: false }) })} busy="Keeping" done="Kept">Keep the change</ProgressButton></div>
            )}
            {out.error && <Fault>{out.error}</Fault>}
            {out.stdout && <pre>{out.stdout}</pre>}
            {out.figures.map((f, i) => <img key={i} className="figure" src={`data:image/png;base64,${f}`} alt={`Figure ${i + 1}`} />)}
            {out.result?.type === 'table' && <><p className="soft">{num(out.result.total)} rows</p><DataTable sheet={out.result} max={500} /></>}
            {out.result?.type === 'text' && <pre>{out.result.text}</pre>}
            {nothing && <p className="field-none">The code ran and printed nothing.</p>}
          </motion.section>
        )}
      </div>
    </div>
  )
}
