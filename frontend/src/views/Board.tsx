import { Download, FileSpreadsheet, GripVertical, MoreHorizontal, Pencil, Plus } from 'lucide-react'
import { motion, useMotionValue, useReducedMotion, useSpring, useTransform, useVelocity } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { api, download } from '../api'
import { short } from '../format'
import { KindIcon } from '../icons'
import { attempt, focus, openChart, putMeta, say, set, setBoard, useApp } from '../store'
import { useDark } from '../theme'
import type { BoardItem, Meta } from '../types'
import { HoldButton, ProgressButton } from '../ui/buttons'
import { Combo, Menu, MenuItem, MenuLine } from '../ui/controls'
import { Bone, Fault, Handoff, Modal, Ticker } from '../ui/feedback'
import { usePicture } from './Charts'
import { Glyph } from './glyphs'

export function Board() {
  const saved = useApp((s) => s.board)
  const tables = useApp((s) => s.tables)
  const metas = useApp((s) => s.meta)
  const [items, setItems] = useState(saved)
  const [adding, setAdding] = useState(false)
  const [title, setTitle] = useState(() => localStorage.getItem('nuqta-board') ?? 'Dashboard')
  const cards = useRef(new Map<string, HTMLElement>())
  const moved = useRef(false)
  useEffect(() => setItems(saved), [saved])
  useEffect(() => {
    for (const id of new Set(saved.map((b) => b.dataset))) if (!metas[id]) void attempt(async () => putMeta(await api(`tables/${id}`)))
  }, [saved]) // eslint-disable-line

  const over = (id: string, x: number, y: number) => {
    // Swap places with the card under the pointer.
    for (const [other, el] of cards.current) {
      if (other === id) continue
      const r = el.getBoundingClientRect()
      if (x < r.left || x > r.right || y < r.top || y > r.bottom) continue
      setItems((list) => {
        const from = list.findIndex((b) => b.id === id)
        const to = list.findIndex((b) => b.id === other)
        if (from < 0 || to < 0 || list[from].kind !== list[to].kind) return list
        const next = [...list]
        next.splice(to, 0, next.splice(from, 1)[0])
        moved.current = true
        return next
      })
      return
    }
  }
  const dropCard = () => {
    if (moved.current) void setBoard(items)
    moved.current = false
  }
  const shift = (b: BoardItem, by: number) => {
    const same = items.filter((x) => x.kind === b.kind)
    const other = same[same.indexOf(b) + by]
    if (!other) return
    void setBoard(items.map((x) => (x === b ? other : x === other ? b : x)))
  }
  const card = (b: BoardItem) => ({ b, meta: metas[b.dataset], over, onDrop: dropCard, hold: (el: HTMLElement | null) => void (el ? cards.current.set(b.id!, el) : cards.current.delete(b.id!)), shift: (n: number) => shift(b, n) })

  return (
    <div className="board">
      <header className="board-head">
        <input className="board-title" aria-label="Dashboard title" value={title} size={Math.max(8, title.length)} onChange={(e) => { setTitle(e.target.value); localStorage.setItem('nuqta-board', e.target.value) }} />
        <span className="grow" />
        <button type="button" className="btn btn-quiet" onClick={() => setAdding(true)}><Plus size={15} />Add a number</button>
        {items.length > 0 && <ProgressButton onRun={() => attempt(async () => download(await api('board/export/xlsx', { title })))} busy="Building" done="Saved"><FileSpreadsheet size={15} />Save linked workbook</ProgressButton>}
        {items.length > 0 && <ProgressButton onRun={() => attempt(async () => download(await api('board/export', { title })))} busy="Drawing" done="Saved"><Download size={15} />Save as web page</ProgressButton>}
      </header>
      {!items.length && (
        <div className="board-empty">
          <div className="board-ghosts" aria-hidden>{['bar', 'line', 'pie'].map((g) => <Glyph key={g} id={g} />)}</div>
          <h2>Nothing here yet</h2>
          <p>Open a chart and press <b>Add to dashboard</b>, or add a single number such as total sales. Charts here follow your data when it changes.</p>
          <button type="button" className="btn btn-primary" onClick={() => set({ view: 'charts', chart: null })}>Go to charts</button>
        </div>
      )}
      <div className="kpis">{items.filter((b) => b.kind === 'kpi').map((b) => <Card key={b.id} {...card(b)} />)}</div>
      <div className="board-grid">{items.filter((b) => b.kind === 'chart').map((b) => <Card key={b.id} {...card(b)} />)}</div>
      {items.length > 1 && <div className="board-foot"><HoldButton className="btn-small" onConfirm={() => { const old = items; void setBoard([]); say('Dashboard cleared', () => void setBoard(old)) }}>Clear the dashboard</HoldButton></div>}
      <AddNumber open={adding} close={() => setAdding(false)} tables={tables} metas={metas} />
    </div>
  )
}

/** Velocity tilt. A dragged card leans with its speed and settles when it stops. */
function Card({ b, meta, over, onDrop, hold, shift }: { b: BoardItem; meta?: Meta; over: (id: string, x: number, y: number) => void; onDrop: () => void; hold: (el: HTMLElement | null) => void; shift: (n: number) => void }) {
  const calm = useReducedMotion()
  const x = useMotionValue(0)
  const speed = useVelocity(x)
  const lean = useSpring(useTransform(speed, [-1600, 0, 1600], calm ? [0, 0, 0] : [-5, 0, 5]), { stiffness: 260, damping: 18, mass: 0.5 })
  const [up, setUp] = useState(false)
  const [naming, setNaming] = useState(false)
  const board = useApp((s) => s.board)
  const remove = () => {
    void setBoard(board.filter((i) => i.id !== b.id))
    say(`${b.title} removed`, () => void setBoard(board))
  }
  const rename = (t: string) => {
    setNaming(false)
    if (t.trim() && t !== b.title) void setBoard(board.map((i) => (i.id === b.id ? { ...i, title: t.trim(), params: b.kind === 'chart' ? { ...i.params, title: t.trim() } : i.params } : i)))
  }
  return (
    <motion.article ref={hold} layout className={`tile tile-${b.kind}`} data-up={up} drag dragSnapToOrigin dragMomentum={false} dragElastic={1} style={{ x, rotate: lean, zIndex: up ? 5 : undefined }}
      whileDrag={{ scale: 1.03 }} transition={{ layout: { type: 'spring', stiffness: 380, damping: 34 } }} onDragStart={() => setUp(true)} onDrag={(_, i) => over(b.id!, i.point.x - scrollX, i.point.y - scrollY)} onDragEnd={() => { setUp(false); onDrop() }}>
      <header>
        <GripVertical size={14} className="grip" aria-hidden />
        {naming ? <input autoFocus className="input" aria-label="Title" defaultValue={b.title} onPointerDown={(e) => e.stopPropagation()} onBlur={(e) => rename(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') rename(e.currentTarget.value); if (e.key === 'Escape') setNaming(false) }} /> : <h3>{b.title}</h3>}
        <Menu align="end" trigger={<button type="button" className="icon-btn small" aria-label={`Options for ${b.title}`} onPointerDownCapture={(e) => e.stopPropagation()}><MoreHorizontal size={15} /></button>}>
          <MenuItem icon={<Pencil size={15} />} onSelect={() => setTimeout(() => setNaming(true), 30)}>Rename</MenuItem>
          {b.kind === 'chart' && <MenuItem onSelect={() => attempt(async () => { await focus(b.dataset); openChart(b.type, b.params) })}>Edit the chart</MenuItem>}
          <MenuItem onSelect={() => shift(-1)}>Move earlier</MenuItem>
          <MenuItem onSelect={() => shift(1)}>Move later</MenuItem>
          <MenuLine />
          <MenuItem bad onSelect={remove}>Remove</MenuItem>
        </Menu>
      </header>
      {b.kind === 'kpi' ? <Kpi b={b} meta={meta} /> : <BoardChart b={b} meta={meta} />}
    </motion.article>
  )
}

function BoardChart({ b, meta }: { b: BoardItem; meta?: Meta }) {
  const dark = useDark()
  // Charts without a style of their own follow the theme.
  const style = dark && (b.params.style ?? 'clean') === 'clean' ? 'dark' : b.params.style
  const { pic, fault } = usePicture(meta, b.type, { ...b.params, style, bare: true, font: Math.max(1.25, Number(b.params.font) || 1) }, 110)
  if (fault) return <Fault>{fault}</Fault>
  return <Handoff ready={!!pic} skeleton={<Bone h={230} r={6} />}><img draggable={false} src={pic && `data:image/png;base64,${pic.image}`} alt={b.title} /></Handoff>
}

function Kpi({ b, meta }: { b: BoardItem; meta?: Meta }) {
  const [v, setV] = useState<{ value: any; label: string } | null>(null)
  const [fault, setFault] = useState('')
  useEffect(() => {
    if (!meta) return
    let on = true
    api(`tables/${b.dataset}/kpi`, { params: b.params }).then((r) => on && (setV(r), setFault('')), (e) => on && setFault(e.message))
    return () => void (on = false)
  }, [b.dataset, JSON.stringify(b.params), meta?.version]) // eslint-disable-line
  if (fault) return <Fault>{fault}</Fault>
  if (!v) return <Bone w="60%" h={34} />
  return <p className="kpi-value">{typeof v.value === 'number' ? <Ticker value={v.value} format={short} /> : String(v.value ?? '–')}</p>
}

function AddNumber({ open, close, tables, metas }: { open: boolean; close: () => void; tables: { id: string; name: string }[]; metas: Record<string, Meta> }) {
  const active = useApp((s) => s.active)
  const kpis = useApp((s) => s.boot!.kpis)
  const board = useApp((s) => s.board)
  const [table, setTable] = useState('')
  const [how, setHow] = useState('sum')
  const [column, setColumn] = useState('')
  const id = table || active || ''
  const m = metas[id]
  const able = (m?.columns ?? []).filter((c) => ['count', 'nunique'].includes(how) || c.kind === 'number')
  useEffect(() => {
    if (open && id && !m) void attempt(async () => putMeta(await api(`tables/${id}`)))
  }, [open, id, m])
  const add = async () => {
    if (how !== 'count' && !column) throw new Error('column')
    const label = how === 'count' ? (column ? `Rows with ${column}` : `Rows in ${m.name}`) : `${kpis[how]} ${column}`
    await setBoard([...board, { dataset: id, kind: 'kpi', type: 'kpi', params: { how, column }, title: label }])
    close()
  }
  return (
    <Modal open={open} onClose={close} title="Add a number" about="One figure that updates with the data.">
      <div className="fields">
        {tables.length > 1 && <div className="field"><div className="field-label">Table</div><Combo label="Table" value={id} options={tables.map((t) => ({ value: t.id, label: t.name }))} onChange={(v) => { setTable(v); setColumn('') }} /></div>}
        <div className="field"><div className="field-label">Show the</div><Combo label="Show the" value={how} options={Object.entries(kpis).map(([value, label]) => ({ value, label }))} onChange={(v) => { setHow(v); setColumn('') }} /></div>
        <div className="field"><div className="field-label">Of{how === 'count' && <i>optional</i>}</div><Combo label="Column" value={column} optional={how === 'count'} placeholder={how === 'count' ? 'All rows' : 'Choose a column'} options={able.map((c) => ({ value: c.name, label: c.name, icon: <KindIcon kind={c.kind} /> }))} onChange={setColumn} /></div>
      </div>
      <footer className="modal-foot"><ProgressButton onRun={add} busy="Adding" done="Added">Add to dashboard</ProgressButton></footer>
    </Modal>
  )
}
