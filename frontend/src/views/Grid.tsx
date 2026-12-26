import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowDown, ArrowUp, ArrowDownAZ, ArrowUpAZ, ChartColumn, Info, ListOrdered, Trash2, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { DropdownMenu } from 'radix-ui'
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { cellText, plural } from '../format'
import { Icon, KindIcon } from '../icons'
import { apply, attempt, complain, EMPTY_GRID, openChart, openOp, openStudy, patchGrid, set, useApp } from '../store'
import type { Column, Meta, Params } from '../types'
import { MenuItem, MenuLabel, MenuLine } from '../ui/controls'
import { Bone } from '../ui/feedback'

const ROW = 33
const HEAD = 74
const GUTTER = 58
const BLOCK = 100

interface Block { rows: any[][]; positions: number[] }

/** Rows are fetched in blocks as they scroll into view and forgotten when the data changes. */
function useRows(meta: Meta, sort: { column: string; desc: boolean }[], search: string) {
  const key = JSON.stringify([meta.id, meta.version, sort, search])
  const cache = useRef<{ key: string; blocks: Map<number, Block | null> }>({ key: '', blocks: new Map() })
  const [state, setState] = useState<{ key: string; total: number; tick: number }>({ key: '', total: 0, tick: 0 })
  if (cache.current.key !== key) cache.current = { key, blocks: new Map() }

  const want = useCallback((first: number, last: number) => {
    const mine = cache.current
    for (let b = Math.max(0, Math.floor(first / BLOCK)); b <= Math.floor(last / BLOCK); b++) {
      if (mine.blocks.has(b)) continue
      mine.blocks.set(b, null)
      api(`tables/${meta.id}/rows`, { offset: b * BLOCK, limit: BLOCK, sort, search }).then(
        (r) => {
          if (cache.current !== mine) return
          mine.blocks.set(b, { rows: r.rows, positions: r.positions })
          setState((s) => ({ key, total: r.total, tick: s.tick + 1 }))
        },
        (e) => {
          mine.blocks.delete(b)
          if (cache.current === mine) complain(e)
        },
      )
    }
  }, [key]) // eslint-disable-line

  const row = (i: number) => {
    const b = cache.current.blocks.get(Math.floor(i / BLOCK))
    return b ? { values: b.rows[i % BLOCK], position: b.positions[i % BLOCK] } : undefined
  }
  return { want, row, total: state.key === key ? state.total : undefined, last: state.total }
}

const guess = (c: Column) => {
  const body = c.kind === 'text' ? Math.min(c.longest ?? 10, 26) : c.kind === 'date' ? (c.date_only ? 10 : 19) : 9
  return Math.round(Math.min(280, Math.max(118, Math.max(c.name.length * 7.6 + 46, body * 7.4 + 26))))
}

export function Grid({ meta }: { meta: Meta }) {
  const view = useApp((s) => s.grid[meta.id]) ?? EMPTY_GRID
  const flash = useApp((s) => s.flash)
  const chosen = useApp((s) => s.column)
  const [search, setSearch] = useState(view.search)
  useEffect(() => {
    const t = setTimeout(() => setSearch(view.search), 220)
    return () => clearTimeout(t)
  }, [view.search])

  const data = useRows(meta, view.sort, search)
  const total = data.total ?? (search ? data.last : meta.rows)
  const box = useRef<HTMLDivElement>(null)
  const [widths, setWidths] = useState<Record<string, number>>({})
  const [cursor, setCursor] = useState<{ row: number; col: number } | null>(null)
  const [edit, setEdit] = useState<{ row: number; col: number; text: string } | null>(null)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const anchor = useRef<number | null>(null)
  const cols = meta.columns

  const rowV = useVirtualizer({ count: total, getScrollElement: () => box.current, estimateSize: () => ROW, overscan: 10, scrollPaddingStart: HEAD, scrollPaddingEnd: 12 })
  const colV = useVirtualizer({ horizontal: true, count: cols.length, getScrollElement: () => box.current, estimateSize: (i) => widths[cols[i].name] ?? guess(cols[i]), overscan: 3, scrollPaddingStart: GUTTER, scrollPaddingEnd: 12 })
  const shape = cols.map((c) => `${c.name}:${widths[c.name] ?? guess(c)}`).join('|')
  useEffect(() => colV.measure(), [shape]) // eslint-disable-line

  const rows = rowV.getVirtualItems()
  const across = colV.getVirtualItems()
  const first = rows[0]?.index ?? 0
  const last = rows[rows.length - 1]?.index ?? 40
  useEffect(() => data.want(first, Math.max(last, first + 20)), [first, last, data.want]) // eslint-disable-line
  useEffect(() => {
    setPicked(new Set())
    setEdit(null)
  }, [meta.version, meta.id])
  useEffect(() => {
    box.current?.scrollTo({ top: 0 })
    setCursor(null)
  }, [meta.id, search, view.sort])

  const flashing = useMemo(() => new Set(flash.columns), [flash])
  useEffect(() => {
    // Bring a new column into view so the result of an action is never off screen.
    const at = cols.findIndex((c) => flashing.has(c.name))
    if (flash.key && at >= 0) colV.scrollToIndex(at, { align: 'auto' })
  }, [flash.key]) // eslint-disable-line

  const commit = async () => {
    if (!edit) return
    const r = data.row(edit.row)
    const c = cols[edit.col]
    setEdit(null)
    box.current?.focus({ preventScroll: true })
    if (!r || cellText(r.values[edit.col]) === edit.text) return
    await attempt(() => apply('set_cell', { column: c.name, row: r.position, value: edit.text }))
  }
  const begin = (row: number, col: number, text?: string) => {
    const r = data.row(row)
    if (r) setEdit({ row, col, text: text ?? cellText(r.values[col]) })
  }
  const keys = (e: React.KeyboardEvent) => {
    if (edit || (e.target as HTMLElement).closest('.grid-head')) return
    const at = cursor ?? { row: first, col: 0 }
    const page = Math.max(1, Math.floor((box.current?.clientHeight ?? 400) / ROW) - 3)
    const move: Record<string, [number, number]> = { ArrowDown: [1, 0], ArrowUp: [-1, 0], ArrowRight: [0, 1], ArrowLeft: [0, -1], PageDown: [page, 0], PageUp: [-page, 0], Home: [0, -1e6], End: [0, 1e6] }
    if (move[e.key]) {
      e.preventDefault()
      const next = cursor ? { row: Math.min(total - 1, Math.max(0, at.row + move[e.key][0])), col: Math.min(cols.length - 1, Math.max(0, at.col + move[e.key][1])) } : at
      setCursor(next)
      rowV.scrollToIndex(next.row, { align: 'auto' })
      colV.scrollToIndex(next.col, { align: 'auto' })
    } else if (cursor && (e.key === 'Enter' || e.key === 'F2')) {
      e.preventDefault()
      begin(cursor.row, cursor.col)
    } else if (cursor && (e.key === 'c' || e.key === 'C') && (e.ctrlKey || e.metaKey)) {
      void navigator.clipboard?.writeText(cellText(data.row(cursor.row)?.values[cursor.col]))
    } else if (e.key === 'Escape') setPicked(new Set())
    else if (cursor && e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault()
      begin(cursor.row, cursor.col, e.key)
    }
  }
  const pick = (i: number, e: React.MouseEvent) => {
    const next = new Set(picked)
    if (e.shiftKey && anchor.current !== null) for (let k = Math.min(anchor.current, i); k <= Math.max(anchor.current, i); k++) {
      const p = data.row(k)?.position
      if (p !== undefined) next.add(p)
    }
    else {
      const p = data.row(i)?.position
      if (p === undefined) return
      next.has(p) ? next.delete(p) : next.add(p)
      anchor.current = i
    }
    setPicked(next)
  }

  const wide = GUTTER + colV.getTotalSize()
  return (
    <div className="grid-shell">
      <AnimatePresence initial={false}>
        {(view.sort.length > 0 || view.search) && (
          <motion.div className="grid-note" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.18 }}>
            <div>
              {view.search && <span><b>{total.toLocaleString()}</b> of {plural(meta.rows, 'row')} contain “{view.search}”</span>}
              {view.sort.map((s) => <span key={s.column} className="chip">{s.desc ? <ArrowDown size={13} aria-hidden /> : <ArrowUp size={13} aria-hidden />}{s.column}<button type="button" aria-label={`Stop sorting by ${s.column}`} onClick={() => patchGrid(meta.id, { sort: view.sort.filter((x) => x !== s) })}><X size={12} /></button></span>)}
              {view.sort.length > 0 && <button type="button" className="link" onClick={() => attempt(async () => { await apply('sort_rows', { sorts: view.sort }); patchGrid(meta.id, { sort: [] }) })}>Keep this order in the data</button>}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      <div className="grid" ref={box} tabIndex={0} role="grid" aria-label={`${meta.name}, ${plural(meta.rows, 'row')}`} aria-rowcount={total} aria-colcount={cols.length} onKeyDown={keys}>
        <div className="grid-head" style={{ width: wide, height: HEAD }} role="row">
          <div className="grid-corner" style={{ width: GUTTER }} />
          {across.map((v) => {
            const c = cols[v.index]
            const s = view.sort.find((x) => x.column === c.name)
            return (
              <div key={c.name} className="grid-th" role="columnheader" aria-sort={s ? (s.desc ? 'descending' : 'ascending') : undefined} data-chosen={chosen === c.name} data-flash={flashing.has(c.name) ? flash.key % 2 : undefined} style={{ left: GUTTER + v.start, width: v.size }}>
                <Head c={c} meta={meta} sorted={s} />
                <span className="grid-size" onPointerDown={(e) => {
                  e.preventDefault()
                  const x = e.clientX
                  const w = v.size
                  const go = (m: PointerEvent) => setWidths((o) => ({ ...o, [c.name]: Math.max(72, w + m.clientX - x) }))
                  window.addEventListener('pointermove', go)
                  window.addEventListener('pointerup', () => window.removeEventListener('pointermove', go), { once: true })
                }} onDoubleClick={() => setWidths(({ [c.name]: _, ...rest }) => rest)} />
              </div>
            )
          })}
        </div>
        <div className="grid-body" style={{ width: wide, height: rowV.getTotalSize() }}>
          {rows.map((r) => {
            const d = data.row(r.index)
            const on = d && picked.has(d.position)
            return (
              <div key={r.key} className="grid-row" role="row" aria-rowindex={r.index + 1} aria-selected={on} style={{ transform: `translateY(${r.start}px)`, height: ROW }}>
                <button type="button" className="grid-no" tabIndex={-1} style={{ width: GUTTER }} aria-label={`Select row ${(d?.position ?? r.index) + 1}`} onClick={(e) => pick(r.index, e)}>{((d?.position ?? r.index) + 1).toLocaleString()}</button>
                {across.map((v) => {
                  const c = cols[v.index]
                  const here = cursor?.row === r.index && cursor.col === v.index
                  const editing = edit?.row === r.index && edit.col === v.index
                  return (
                    <div key={c.name} role="gridcell" className="grid-td" data-kind={c.kind} data-here={here} data-flash={flashing.has(c.name) ? flash.key % 2 : undefined} style={{ left: GUTTER + v.start, width: v.size, animationDelay: `${Math.min(r.index - first, 24) * 14}ms` }}
                      onMouseDown={() => !editing && setCursor({ row: r.index, col: v.index })} onDoubleClick={() => begin(r.index, v.index)}>
                      {editing ? (
                        <input autoFocus className="grid-edit" aria-label={`${c.name}, row ${r.index + 1}`} value={edit.text} onFocus={(e) => e.target.value.length > 1 && e.target.select()} onChange={(e) => setEdit({ ...edit, text: e.target.value })} onBlur={commit}
                          onKeyDown={(e) => {
                            e.stopPropagation()
                            if (e.key === 'Enter') void commit()
                            if (e.key === 'Escape') {
                              setEdit(null)
                              box.current?.focus({ preventScroll: true })
                            }
                          }} />
                      ) : d ? <Cell v={d.values[v.index]} kind={c.kind} find={search} /> : <Bone w={`${40 + ((r.index * 7 + v.index * 13) % 45)}%`} h={10} />}
                    </div>
                  )
                })}
              </div>
            )
          })}
        </div>
        {data.total === 0 && <p className="grid-none">{search ? `No row contains “${search}”.` : 'This table has no rows.'}</p>}
      </div>
      <AnimatePresence>
        {picked.size > 0 && (
          <motion.div className="pickbar" initial={{ y: 30, opacity: 0, x: '-50%' }} animate={{ y: 0, opacity: 1, x: '-50%' }} exit={{ y: 20, opacity: 0, x: '-50%' }} transition={{ type: 'spring', stiffness: 480, damping: 34 }}>
            <span>{plural(picked.size, 'row')} selected</span>
            <button type="button" className="btn btn-small btn-quiet" onClick={() => attempt(() => apply('delete_rows', { rows: [...picked] }))}><Trash2 size={14} />Delete</button>
            <button type="button" className="icon-btn small" aria-label="Clear selection" onClick={() => setPicked(new Set())}><X size={14} /></button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

const Cell = memo(function Cell({ v, kind, find }: { v: any; kind: string; find: string }) {
  if (v === null || v === undefined) return <span className="gap">missing</span>
  const t = cellText(v)
  if (kind === 'bool') return <span className="yes" data-yes={v === true}>{t}</span>
  const at = find ? t.toLowerCase().indexOf(find.toLowerCase()) : -1
  if (at >= 0) return <span>{t.slice(0, at)}<mark>{t.slice(at, at + find.length)}</mark>{t.slice(at + find.length)}</span>
  return <span>{/^\s|\s$/.test(t) ? <><i className="ws">{'·'.repeat(t.length - t.trimStart().length)}</i>{t.trim()}<i className="ws">{'·'.repeat(t.length - t.trimEnd().length)}</i></> : t}</span>
})

export function Spark({ c, height = 20 }: { c: Column; height?: number }) {
  const top = Math.max(...c.spark, 1)
  if (c.unique > 40 && c.kind === 'text') return <span className="spark-text">{c.unique.toLocaleString()} different</span>
  return <span className={`spark kind-${c.kind}`} style={{ height }} aria-hidden>{c.spark.map((n, i) => <i key={i} style={{ transform: `scaleY(${n ? Math.max(0.08, n / top) : 0.02})`, animationDelay: `${i * 18}ms` }} />)}</span>
}

function Head({ c, meta, sorted }: { c: Column; meta: Meta; sorted?: { desc: boolean } }) {
  const view = useApp((s) => s.grid[meta.id]) ?? EMPTY_GRID
  const sort = (desc: boolean) => patchGrid(meta.id, { sort: sorted && sorted.desc === desc ? [] : [{ column: c.name, desc }, ...view.sort.filter((s) => s.column !== c.name)].slice(0, 1) })
  const ops = useApp((s) => s.boot!.ops)
  const act = (id: string, text: string, preset: Params = { _column: c.name }) => <MenuItem key={id} icon={<Icon name={ops.find((o) => o.id === id)?.icon ?? ''} />} onSelect={() => openOp(id, preset)}>{text}</MenuItem>
  return (
    <DropdownMenu.Root modal={false} onOpenChange={(o) => o && set({ column: c.name })}>
      <DropdownMenu.Trigger className="grid-head-btn" title={c.name}>
        <span className="grid-name"><KindIcon kind={c.kind} /><b>{c.name}</b>{sorted && (sorted.desc ? <ArrowDown size={13} aria-label="sorted, largest first" /> : <ArrowUp size={13} aria-label="sorted, smallest first" />)}</span>
        <Spark c={c} />
        <span className="grid-gaps" data-some={c.missing > 0}>{c.missing ? <><i style={{ transform: `scaleX(${Math.max(0.03, c.missing_pct / 100)})` }} /><em>{c.missing.toLocaleString()} missing</em></> : null}</span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu" align="start" sideOffset={4} collisionPadding={10}>
          {c.missing > 0 && (
            <>
              {act('fill_missing', `Fill ${plural(c.missing, 'missing value')}`)}
              {act('drop_missing_rows', 'Remove rows with gaps here')}
              <MenuLine />
            </>
          )}
          <MenuItem icon={<ArrowUpAZ size={16} />} onSelect={() => sort(false)}>{sorted && !sorted.desc ? 'Stop sorting' : c.kind === 'date' ? 'Oldest first' : c.kind === 'number' ? 'Smallest first' : 'A to Z'}</MenuItem>
          <MenuItem icon={<ArrowDownAZ size={16} />} onSelect={() => sort(true)}>{sorted?.desc ? 'Stop sorting' : c.kind === 'date' ? 'Newest first' : c.kind === 'number' ? 'Largest first' : 'Z to A'}</MenuItem>
          {act('filter_rows', 'Keep or remove rows', { conditions: [{ column: c.name, op: c.kind === 'number' ? 'gt' : c.kind === 'date' ? 'ge' : 'eq', value: c.kind === 'bool' ? 'true' : '' }] })}
          <MenuLine />
          <MenuLabel>{c.kind === 'number' ? 'Numbers' : c.kind === 'date' ? 'Dates' : c.kind === 'text' ? 'Text' : 'Column'}</MenuLabel>
          {c.kind === 'number' && [act('outliers', 'Handle outliers'), act('math_columns', 'Calculate with it'), act('bin_numbers', 'Group into ranges'), act('round_numbers', 'Round')]}
          {c.kind === 'text' && [act('find_replace', 'Find and replace'), act('map_values', 'Merge spellings'), act('split_column', 'Split into columns'), act('change_case', 'Change capitals')]}
          {c.kind === 'date' && [act('date_parts', 'Take out year, month, day'), act('by_period', 'Total by week or month'), act('date_gap', 'Time between dates')]}
          {act('change_type', 'Change type')}
          {act('rename_columns', 'Rename', { pairs: [{ from: c.name, to: c.name }] })}
          <MenuLine />
          <MenuItem icon={<ChartColumn size={16} />} onSelect={() => openChart(c.kind === 'number' ? 'hist' : c.kind === 'date' ? 'line' : 'bar', { x: c.name })}>Chart it</MenuItem>
          <MenuItem icon={<ListOrdered size={16} />} onSelect={() => { set({ column: c.name }); openStudy('counts') }}>Count the values</MenuItem>
          <MenuItem icon={<Info size={16} />} onSelect={() => set({ panel: 'column', op: null, drawer: 'side', column: c.name })}>Column details</MenuItem>
          <MenuLine />
          <MenuItem bad icon={<Trash2 size={16} />} onSelect={() => attempt(() => apply('drop_columns', { columns: [c.name] }))}>Delete column</MenuItem>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}
