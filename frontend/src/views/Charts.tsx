import { ChevronDown, Code2, Download, LayoutGrid } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useMemo, useState } from 'react'
import { api, download } from '../api'
import { Fields } from '../form/Fields'
import { initial } from '../form/logic'
import { attempt, openChart, pin, sameItem, set, setBoard, useApp } from '../store'
import type { ChartSpec, Meta, Params } from '../types'
import { CopyButton, PinButton } from '../ui/buttons'
import { Menu, MenuItem, useSettled } from '../ui/controls'
import { Bone, Fault, Handoff } from '../ui/feedback'
import { Glyph } from './glyphs'

interface Picture { image: string; code: string; title: string }
const drawn = new Map<string, Picture>()
const src = (p: Picture) => `data:image/png;base64,${p.image}`

/** Draws a chart on the server. Finished pictures are kept, so going back is instant. */
export function usePicture(meta: Meta | undefined, type: string, params: Params, dpi = 144) {
  const key = meta ? JSON.stringify([meta.id, meta.version, type, params, dpi]) : ''
  const [state, setState] = useState<{ key: string; pic?: Picture; fault?: string }>({ key: '' })
  useEffect(() => {
    if (!meta) return
    if (drawn.has(key)) return setState({ key, pic: drawn.get(key) })
    const stop = new AbortController()
    api<Picture>(`tables/${meta.id}/chart`, { type, params, dpi }, 'POST', stop.signal).then(
      (pic) => {
        if (drawn.size > 60) drawn.delete(drawn.keys().next().value!)
        drawn.set(key, pic)
        setState({ key, pic })
      },
      (e) => e.name !== 'AbortError' && setState({ key, fault: e.message }),
    )
    return () => stop.abort()
  }, [key]) // eslint-disable-line
  const now = drawn.get(key)
  return { pic: now ?? state.pic, fault: state.key === key ? state.fault : undefined, fresh: !!now || state.key === key }
}

export function Charts({ meta }: { meta: Meta }) {
  const specs = useApp((s) => s.boot!.charts)
  const chart = useApp((s) => s.chart)
  const spec = specs.find((c) => c.id === chart?.type)
  return (
    <div className="split charts">
      <aside className="tools types" aria-label="Chart types">
        <button type="button" className="tool" aria-current={!chart || undefined} onClick={() => set({ chart: null })}><LayoutGrid size={16} />Suggestions</button>
        {[...new Set(specs.map((c) => c.group))].map((g) => (
          <section key={g}>
            <h3>{g}</h3>
            <div className="type-grid">{specs.filter((c) => c.group === g).map((c) => <button key={c.id} type="button" className="type" title={c.blurb} aria-pressed={chart?.type === c.id} onClick={() => openChart(c.id, {})}><Glyph id={c.id} /><span>{c.title}</span></button>)}</div>
          </section>
        ))}
      </aside>
      {spec && chart ? <Maker key={chart.key} meta={meta} spec={spec} preset={chart.params} /> : <Suggestions meta={meta} />}
    </div>
  )
}

function Suggestions({ meta }: { meta: Meta }) {
  const [list, setList] = useState<{ type: string; params: Params; reason: string; title: string }[] | null>(null)
  useEffect(() => {
    let on = true
    setList(null)
    void attempt(async () => {
      const r = await api(`tables/${meta.id}/suggest`)
      if (on) setList(r.charts)
    })
    return () => void (on = false)
  }, [meta.id, meta.version])
  return (
    <div className="stage scroll">
      <div className="stage-head"><h2>Start with one of these</h2><p className="soft">Picked from the columns in {meta.name}. Open one to change it.</p></div>
      {list && !list.length && <p className="field-none">There is not enough data here for a suggestion. Choose a chart type on the left.</p>}
      <div className="suggest">{(list ?? Array.from({ length: 6 }, () => null)).map((s, i) => (s ? <Suggestion key={s.type + s.title} meta={meta} s={s} i={i} /> : <div key={i} className="suggestion"><Bone h={190} r={8} /></div>))}</div>
    </div>
  )
}

function Suggestion({ meta, s, i }: { meta: Meta; s: { type: string; params: Params; reason: string; title: string }; i: number }) {
  const { pic, fault, fresh } = usePicture(meta, s.type, s.params, 90)
  if (fault) return null
  return (
    <motion.button type="button" className="suggestion" onClick={() => openChart(s.type, s.params)} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05, duration: 0.3, ease: [0.2, 0.8, 0.2, 1] }}>
      <Handoff ready={!!pic && fresh} skeleton={<Bone h={190} r={6} />}><img src={pic && src(pic)} alt={s.title} /></Handoff>
      <span>{s.reason}</span>
    </motion.button>
  )
}

function Maker({ meta, spec, preset }: { meta: Meta; spec: ChartSpec; preset: Params }) {
  const look = useApp((s) => s.boot!.look)
  const board = useApp((s) => s.board)
  const [value, setValue] = useState<Params>(() => initial([...spec.fields, ...look], meta.columns, asPreset(spec, preset), true))
  const [styling, setStyling] = useState(false)
  const [code, setCode] = useState(false)
  const settled = useSettled(value, 320)
  const { pic, fault, fresh } = usePicture(meta, spec.id, settled)
  const item = useMemo(() => ({ dataset: meta.id, kind: 'chart' as const, type: spec.id, params: settled, title: pic?.title ?? spec.title }), [meta.id, spec, settled, pic])
  const at = board.findIndex((b) => sameItem(b, item))
  const saveAs = (format: string) => attempt(async () => download(await api(`tables/${meta.id}/chart/export`, { type: spec.id, params: settled, format })))
  return (
    <>
      <div className="stage">
        <div className="stage-bar">
          <div><h2>{spec.title}</h2><p className="soft">{spec.blurb}</p></div>
          <PinButton pinned={at >= 0} onToggle={() => (at >= 0 ? setBoard(board.filter((_, i) => i !== at)) : pin(item))} />
          <Menu align="end" trigger={<button type="button" className="btn btn-quiet"><Download size={15} />Save<ChevronDown size={14} className="chevron" /></button>}>
            <MenuItem note="for documents" onSelect={() => saveAs('png')}>PNG picture</MenuItem>
            <MenuItem note="smallest file" onSelect={() => saveAs('jpg')}>JPG picture</MenuItem>
            <MenuItem note="sharp at any size" onSelect={() => saveAs('svg')}>SVG drawing</MenuItem>
            <MenuItem note="for printing" onSelect={() => saveAs('pdf')}>PDF page</MenuItem>
          </Menu>
        </div>
        <div className="canvas" data-stale={!fresh}>
          {fault ? <Fault>{fault}</Fault> : <Handoff ready={!!pic} className="canvas-in" skeleton={<ChartBones />}><img key={spec.id} src={pic && src(pic)} alt={pic?.title ?? ''} /></Handoff>}
        </div>
        <div className="code-toggle">
          <div className="between"><button type="button" className="link" aria-expanded={code} onClick={() => setCode(!code)}><Code2 size={14} />{code ? 'Hide the code' : 'Show the matplotlib code'}</button>{code && pic && <CopyButton text={pic.code} />}</div>
          <AnimatePresence initial={false}>{code && pic && <motion.pre initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}>{pic.code}</motion.pre>}</AnimatePresence>
        </div>
      </div>
      <aside className="options" aria-label="Chart settings">
        <Fields fields={spec.fields} value={value} onChange={setValue} cols={meta.columns} table={meta.id} />
        <button type="button" className="fold" aria-expanded={styling} onClick={() => setStyling(!styling)}>Colours and style<ChevronDown size={15} className="turn" /></button>
        <AnimatePresence initial={false}>{styling && <motion.div initial={{ height: 0, opacity: 0, overflow: 'hidden' }} animate={{ height: 'auto', opacity: 1, transitionEnd: { overflow: 'visible' } }} exit={{ height: 0, opacity: 0, overflow: 'hidden' }}><Fields fields={look} value={value} onChange={setValue} cols={meta.columns} table={meta.id} /></motion.div>}</AnimatePresence>
      </aside>
    </>
  )
}

/** A preset may name one column where the chart wants a list, or the other way round. */
function asPreset(spec: ChartSpec, p: Params): Params {
  const out: Params = {}
  for (const [k, v] of Object.entries(p)) {
    const f = spec.fields.find((x) => x.name === k)
    out[k] = f?.type === 'columns' && typeof v === 'string' ? [v] : f?.type === 'column' && Array.isArray(v) ? (v[0] ?? '') : v
  }
  return out
}

const ChartBones = () => <div className="chart-bones"><Bone w="34%" h={18} /><div>{[44, 70, 38, 86, 58, 74, 30].map((h, i) => <Bone key={i} h={`${h}%`} w="9%" r={4} />)}</div></div>
