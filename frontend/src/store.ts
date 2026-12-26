import { create } from 'zustand'
import { api, download } from './api'
import type { BoardItem, Boot, Brief, Choose, Health, Meta, Params } from './types'

export type View = 'table' | 'charts' | 'analysis' | 'sql' | 'python' | 'board'
export type Panel = 'health' | 'column' | 'steps'
export interface GridView {
  sort: { column: string; desc: boolean }[]
  search: string
}
export interface Toast {
  id: number
  text: string
  tone: 'ok' | 'bad'
  undo?: () => void
}
export interface OpenOp {
  id: string
  preset: Params
  key: number
}

interface State {
  boot: Boot | null
  failed: string
  tables: Brief[]
  board: BoardItem[]
  active: string | null
  meta: Record<string, Meta>
  health: Record<string, Health>
  view: View
  panel: Panel
  op: OpenOp | null
  column: string | null
  grid: Record<string, GridView>
  flash: { columns: string[]; key: number }
  drawer: 'none' | 'tools' | 'side'
  dialog: 'none' | 'open' | 'palette' | 'shortcuts' | 'source'
  openTab: string
  choose: Choose | null
  trust: { name: string; run: () => Promise<void>; code?: string[] } | null
  chart: { type: string; params: Params; key: number } | null
  study: { id: string; key: number } | null
  toasts: Toast[]
}

export const useApp = create<State>(() => ({
  boot: null, failed: '', tables: [], board: [], active: null, meta: {}, health: {}, view: 'table', panel: 'health', op: null, column: null, grid: {},
  flash: { columns: [], key: 0 }, drawer: 'none', dialog: 'none', openTab: 'file', choose: null, trust: null, chart: null, study: null, toasts: [],
}))

export const set = useApp.setState
export const get = useApp.getState
let counter = 1

// -------------------------------------------------------------------- toasts

export function say(text: string, undo?: () => void, tone: Toast['tone'] = 'ok') {
  const id = counter++
  set((s) => ({ toasts: [...s.toasts.slice(-3), { id, text, undo, tone }] }))
}
export const drop = (id: number) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }))
export const complain = (e: unknown) => say((e as Error).message || 'Something went wrong.', undefined, 'bad')

/** Run something and show a message if it fails. */
export async function attempt<T>(work: () => Promise<T>): Promise<T | undefined> {
  try {
    return await work()
  } catch (e) {
    complain(e)
  }
}

// -------------------------------------------------------------------- tables

export const useMeta = (): Meta | null => useApp((s) => (s.active ? (s.meta[s.active] ?? null) : null))
export const EMPTY_GRID: GridView = { sort: [], search: '' }

export async function start() {
  try {
    const boot = await api<Boot>('boot')
    set({ boot, tables: boot.tables, board: boot.board, failed: '' })
    if (boot.tables.length) await focus(boot.tables[0].id)
  } catch (e) {
    set({ failed: (e as Error).message })
  }
}

export async function focus(id: string) {
  set({ active: id, op: null, column: null, chart: null, study: null, ...(get().view === 'board' ? { view: 'table' as View } : {}) })
  if (!get().meta[id]) await attempt(async () => putMeta(await api(`tables/${id}`)))
  void checkHealth(id)
}

export function putMeta(m: Meta) {
  set((s) => {
    const old = s.meta[m.id]
    const known = new Set(old?.columns.map((c) => c.name))
    const fresh = old && old.version !== m.version ? m.columns.map((c) => c.name).filter((n) => !known.has(n)) : []
    const names = new Set(m.columns.map((c) => c.name))
    const grid = s.grid[m.id] ?? EMPTY_GRID
    return {
      meta: { ...s.meta, [m.id]: m },
      tables: s.tables.map((t) => (t.id === m.id ? { ...t, name: m.name, var: m.var } : t)),
      grid: { ...s.grid, [m.id]: { ...grid, sort: grid.sort.filter((x) => names.has(x.column)) } },
      column: s.column && s.active === m.id && !names.has(s.column) ? null : s.column,
      flash: fresh.length ? { columns: fresh, key: counter++ } : s.flash,
    }
  })
  if (get().active === m.id) void checkHealth(m.id)
}

const asked: Record<string, number> = {}
export async function checkHealth(id: string) {
  const version = get().meta[id]?.version
  if (version === undefined || (asked[id] === version && get().health[id])) return
  asked[id] = version
  const h = await attempt(() => api<Health>(`tables/${id}/health`))
  if (h && get().meta[id]?.version === version) set((s) => ({ health: { ...s.health, [id]: h } }))
}

export async function took(r: any): Promise<boolean> {
  if (r.choose) {
    set({ choose: r.choose, dialog: 'none' })
    return false
  }
  if (r.trust) {
    set({ dialog: 'none', trust: { name: r.trust.name, run: async () => void (await took(await api('open_project', { token: r.trust.token }))) } })
    return false
  }
  if (r.project) set({ tables: r.tables, board: r.board, meta: {}, health: {}, grid: {}, active: null })
  else set((s) => ({ tables: [...s.tables, ...r.tables] }))
  set({ dialog: 'none', choose: null, trust: null, view: 'table', panel: 'health' })
  const last = r.tables[r.tables.length - 1]
  if (last) await focus(last.id)
  for (const n of r.notes ?? []) say(n)
  return true
}

export async function closeTable(id: string) {
  await attempt(async () => {
    const r = await api(`tables/${id}`, undefined, 'DELETE')
    const at = get().tables.findIndex((t) => t.id === id)
    set((s) => ({ tables: s.tables.filter((t) => t.id !== id), board: r.board }))
    if (get().active === id) {
      const left = get().tables
      if (left.length) await focus(left[Math.max(0, at - 1)].id)
      else set({ active: null, view: 'table', op: null, column: null })
    }
  })
}

// --------------------------------------------------------------------- steps

export function openOp(id: string, preset: Params = {}) {
  set({ op: { id, preset, key: counter++ }, view: 'table', drawer: 'side', dialog: 'none' })
}

export async function apply(op: string, params: Params, asNew?: string) {
  const id = get().active!
  const r = await api(`tables/${id}/apply`, { op, params, as_new: asNew })
  if (r.created) {
    set((s) => ({ tables: [...s.tables, r.created] }))
    await focus(r.created.id)
    say(r.say)
    return
  }
  putMeta(r.table)
  const touched = [params.columns, params.column].flat().filter((c) => typeof c === 'string')
  if (touched.length && !get().flash.columns.some((c) => touched.includes(c))) set((s) => ({ flash: { columns: [...new Set([...touched, ...(s.flash.key === counter - 1 ? s.flash.columns : [])])], key: counter++ } }))
  say(r.say, () => void goto(r.table.cursor - 1, id))
}

export async function goto(cursor: number, id = get().active!) {
  // The offers to undo no longer match where the table is.
  set((s) => ({ toasts: s.toasts.filter((t) => !t.undo) }))
  await attempt(async () => putMeta((await api(`tables/${id}/goto`, { cursor })).table))
}
export const undo = () => {
  const m = get().meta[get().active ?? '']
  if (m && m.cursor > 0) void goto(m.cursor - 1)
}
export const redo = () => {
  const m = get().meta[get().active ?? '']
  if (m && m.cursor < m.steps.length) void goto(m.cursor + 1)
}

export async function replay(recipe: any, trust = false): Promise<void> {
  const id = get().active!
  const r = await api(`tables/${id}/replay`, { recipe, trust })
  if (r.trust) {
    set({ trust: { name: recipe.name || 'this recipe', code: r.trust, run: () => replay(recipe, true) } })
    return
  }
  set({ trust: null })
  putMeta(r.table)
  say(`${r.done} of ${r.done + r.skipped.length} steps were run`)
  for (const s of r.skipped.slice(0, 3)) say(`Skipped “${s.title}”: ${s.reason}`, undefined, 'bad')
}

export function patchGrid(id: string, patch: Partial<GridView>) {
  set((s) => ({ grid: { ...s.grid, [id]: { ...(s.grid[id] ?? EMPTY_GRID), ...patch } } }))
}

// --------------------------------------------------------------------- board

export async function setBoard(items: BoardItem[]) {
  set({ board: items })
  await attempt(async () => set({ board: (await api('board', { items }, 'PUT')).board }))
}
export async function pin(item: BoardItem) {
  await setBoard([...get().board, item])
  say('Added to the dashboard', () => void setBoard(get().board.slice(0, -1)))
}
export const sameItem = (a: BoardItem, b: BoardItem) => a.dataset === b.dataset && a.type === b.type && JSON.stringify(a.params) === JSON.stringify(b.params)

// ---------------------------------------------------------------------- save

export async function save(format: string) {
  const r = await api(`tables/${get().active}/export`, { format })
  download(r)
}

export function openChart(type: string, params: Params) {
  set({ view: 'charts', chart: { type, params, key: counter++ }, dialog: 'none' })
}
export function openStudy(id: string) {
  set({ view: 'analysis', study: { id, key: counter++ }, dialog: 'none' })
}
