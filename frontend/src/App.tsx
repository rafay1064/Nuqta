import { ChevronDown, Command, Download, FileSpreadsheet, FileText, Moon, NotebookText, PanelLeft, PanelRight, Plus, Redo2, Save, ScrollText, Sun, Undo2, X } from 'lucide-react'
import { AnimatePresence, motion, MotionConfig } from 'motion/react'
import { Tooltip } from 'radix-ui'
import { lazy, Suspense, useEffect, useState } from 'react'
import { api, download } from './api'
import { bytes, plural } from './format'
import { attempt, closeTable, EMPTY_GRID, focus, patchGrid, putMeta, redo, save, set, start, undo, useApp, useMeta, type View } from './store'
import { flipTheme } from './theme'
import type { Meta } from './types'
import { HoldButton } from './ui/buttons'
import { Menu, MenuItem, MenuLabel, MenuLine, SearchExpand, Tabs, Tip } from './ui/controls'
import { Bone, Modal, Ticker, Toasts } from './ui/feedback'
import { Board } from './views/Board'
import { Charts } from './views/Charts'
import { Grid } from './views/Grid'
import { ChooseDialog, OpenDialog, SourceDialog, Start, TrustDialog, useDrop } from './views/Open'
import { Palette } from './views/Palette'
import { SidePanel } from './views/SidePanel'
import { Studies } from './views/Studies'
import { Tools } from './views/Tools'

// The code editors are large and only two pages need them.
const Sql = lazy(() => import('./views/Sql').then((m) => ({ default: m.Sql })))
const Python = lazy(() => import('./views/Python').then((m) => ({ default: m.Python })))

const VIEWS: { value: View; label: string }[] = [{ value: 'table', label: 'Table' }, { value: 'charts', label: 'Charts' }, { value: 'analysis', label: 'Analysis' }, { value: 'sql', label: 'SQL' }, { value: 'python', label: 'Python' }, { value: 'board', label: 'Dashboard' }]

export function App() {
  const boot = useApp((s) => s.boot)
  const failed = useApp((s) => s.failed)
  const tables = useApp((s) => s.tables)
  const { over, busy } = useDrop()
  useEffect(() => void start(), [])
  useShortcuts()

  return (
    <MotionConfig reducedMotion="user">
      <Tooltip.Provider delayDuration={450} skipDelayDuration={200}>
        {failed ? <Down message={failed} /> : !boot ? <Splash /> : (
          <div className="app">
            <TopBar />
            {tables.length ? <Workspace /> : <Start over={over} />}
            <OpenDialog />
            <ChooseDialog />
            <TrustDialog />
            <SourceDialog />
            <Palette />
            <Shortcuts />
          </div>
        )}
        <AnimatePresence>{((over && tables.length > 0) || busy > 0) && (
          <motion.div className="dropping" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <motion.div initial={{ scale: 0.9 }} animate={{ scale: 1 }}><img src="/logo.svg" alt="" width={72} height={72} /><b>{busy ? 'Reading the file' : 'Let go to open it'}</b>{busy > 0 && <span className="dropping-bar"><i style={{ transform: `scaleX(${busy})` }} /></span>}</motion.div>
          </motion.div>
        )}</AnimatePresence>
        <Toasts />
      </Tooltip.Provider>
    </MotionConfig>
  )
}

const Splash = () => <div className="splash" aria-label="Starting"><img src="/logo.svg" alt="Nuqta" width={64} height={64} /></div>
function Down({ message }: { message: string }) {
  return <div className="splash"><img src="/logo.svg" alt="" width={56} height={56} /><h1>Nuqta is not answering</h1><p className="soft">{message}</p><button type="button" className="btn btn-primary" onClick={() => void start()}>Try again</button></div>
}

// -------------------------------------------------------------------- top bar

function TopBar() {
  const tables = useApp((s) => s.tables)
  const active = useApp((s) => s.active)
  const [dark, setDark] = useState(document.documentElement.dataset.theme === 'dark')
  useEffect(() => {
    const on = () => setDark(document.documentElement.dataset.theme === 'dark')
    addEventListener('themechange', on)
    return () => removeEventListener('themechange', on)
  }, [])
  return (
    <header className="top">
      <div className="brand"><img src="/logo.svg" alt="" width={28} height={28} /><b>Nuqta</b></div>
      {tables.length > 0 && (
        <nav className="sheets" aria-label="Open tables">
          <AnimatePresence initial={false} mode="popLayout">
            {tables.map((t) => <SheetTab key={t.id} id={t.id} name={t.name} on={t.id === active} />)}
          </AnimatePresence>
          <Tip text="Open data"><button type="button" className="icon-btn" aria-label="Open data" onClick={() => set({ dialog: 'open', openTab: 'file' })}><Plus size={17} /></button></Tip>
        </nav>
      )}
      <span className="grow" />
      {tables.length > 0 && <button type="button" className="find" onClick={() => set({ dialog: 'palette' })}><Command size={14} aria-hidden /><span>Find an action</span><kbd>Ctrl K</kbd></button>}
      <Tip text={dark ? 'Light theme' : 'Dark theme'}><button type="button" className="icon-btn theme" data-dark={dark} aria-label={dark ? 'Use the light theme' : 'Use the dark theme'} onClick={(e) => flipTheme(e.currentTarget)}><span className="swap"><Moon size={17} /><Sun size={17} /></span></button></Tip>
    </header>
  )
}

function SheetTab({ id, name, on }: { id: string; name: string; on: boolean }) {
  const [asking, setAsking] = useState(false)
  const [naming, setNaming] = useState(false)
  const rename = async (v: string) => {
    setNaming(false)
    if (v.trim() && v.trim() !== name) await attempt(async () => putMeta(await api(`tables/${id}/rename`, { name: v })))
  }
  return (
    <motion.div layout className="sheet-tab" data-on={on} initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.92 }} transition={{ type: 'spring', stiffness: 460, damping: 36 }}>
      {on && <motion.span layoutId="sheet-pill" className="sheet-pill" transition={{ type: 'spring', stiffness: 460, damping: 36 }} />}
      {naming ? <input autoFocus className="sheet-name" aria-label="Table name" defaultValue={name} onFocus={(e) => e.target.select()} onBlur={(e) => rename(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') void rename(e.currentTarget.value); if (e.key === 'Escape') setNaming(false) }} />
        : <button type="button" className="sheet-name" aria-current={on || undefined} title={on ? 'Double-click to rename' : name} onClick={() => !on && focus(id)} onDoubleClick={() => setNaming(true)}>{name}</button>}
      {on && <button type="button" className="icon-btn tiny" aria-label={`Close ${name}`} onClick={() => setAsking(true)}><X size={13} /></button>}
      <Modal open={asking} onClose={() => setAsking(false)} title={`Close ${name}?`} about="The table, its steps and its dashboard cards leave Nuqta. Your original file is not touched.">
        <footer className="modal-foot"><button type="button" className="btn btn-quiet" onClick={() => setAsking(false)}>Keep it open</button><HoldButton onConfirm={() => { setAsking(false); void closeTable(id) }}>Hold to close</HoldButton></footer>
      </Modal>
    </motion.div>
  )
}

// ------------------------------------------------------------------ workspace

function Workspace() {
  const view = useApp((s) => s.view)
  const drawer = useApp((s) => s.drawer)
  const meta = useMeta()
  const grid = useApp((s) => (meta ? s.grid[meta.id] : undefined)) ?? EMPTY_GRID
  const board = useApp((s) => s.board.length)
  return (
    <main className="work">
      <div className="bar">
        {view === 'table' && <Tip text="Actions"><button type="button" className="icon-btn only-narrow" aria-label="Actions" aria-expanded={drawer === 'tools'} onClick={() => set({ drawer: drawer === 'tools' ? 'none' : 'tools' })}><PanelLeft size={17} /></button></Tip>}
        <Tabs label="Page" className="views" value={view} onChange={(v) => set({ view: v })} options={VIEWS.map((v) => ({ ...v, label: <>{v.label}{v.value === 'board' && board > 0 && <i className="count">{board}</i>}</> }))} />
        <span className="grow" />
        {meta && view === 'table' && <SearchExpand value={grid.search} onChange={(search) => patchGrid(meta.id, { search })} placeholder="Search in the table" />}
        {meta && <History meta={meta} />}
        {meta && <SaveMenu meta={meta} />}
        {view === 'table' && <Tip text="Details"><button type="button" className="icon-btn only-medium" aria-label="Details" aria-expanded={drawer === 'side'} onClick={() => set({ drawer: drawer === 'side' ? 'none' : 'side' })}><PanelRight size={17} /></button></Tip>}
      </div>
      {view === 'board' ? <Board /> : !meta ? <div className="stage"><Bone h={300} r={10} /></div> : (
        <>
          {view === 'table' && <TablePage meta={meta} drawer={drawer} />}
          {view === 'charts' && <Charts key={meta.id} meta={meta} />}
          {view === 'analysis' && <Studies key={meta.id} meta={meta} />}
          <Suspense fallback={<div className="stage"><Bone h={220} r={10} /></div>}>
            {view === 'sql' && <Sql key={meta.id} meta={meta} />}
            {view === 'python' && <Python key={meta.id} meta={meta} />}
          </Suspense>
        </>
      )}
    </main>
  )
}

function TablePage({ meta, drawer }: { meta: Meta; drawer: string }) {
  return (
    <div className="split table" data-drawer={drawer}>
      <Tools />
      <div className="sheet-area">
        <Grid key={meta.id} meta={meta} />
        <footer className="status">
          <span><Ticker value={meta.rows} /> {meta.rows === 1 ? 'row' : 'rows'}</span><span><Ticker value={meta.cols} /> {meta.cols === 1 ? 'column' : 'columns'}</span>
          <span className="hide-small">{plural(meta.columns.reduce((n, c) => n + c.missing, 0), 'missing cell')}</span>
          <span className="grow" />{meta.source.origin === 'file' ? <button type="button" className="link hide-small" title="Change how this file is read" onClick={() => set({ dialog: 'source' })}>{meta.source.shown}</button> : <span className="hide-small">{meta.source.shown}</span>}<span className="hide-small">{bytes(meta.memory)}</span>
        </footer>
      </div>
      <SidePanel meta={meta} />
      {drawer !== 'none' && <button type="button" className="scrim" aria-label="Close the panel" onClick={() => set({ drawer: 'none' })} />}
    </div>
  )
}

function History({ meta }: { meta: Meta }) {
  const last = meta.steps[meta.cursor - 1]?.title
  const next = meta.steps[meta.cursor]?.title
  return (
    <div className="history">
      <Tip text={last ? `Undo: ${last}` : 'Nothing to undo'}><button type="button" className="icon-btn" aria-label="Undo" disabled={!last} onClick={undo}><Undo2 size={17} /></button></Tip>
      <Tip text={next ? `Redo: ${next}` : 'Nothing to redo'}><button type="button" className="icon-btn" aria-label="Redo" disabled={!next} onClick={redo}><Redo2 size={17} /></button></Tip>
    </div>
  )
}

function SaveMenu({ meta }: { meta: Meta }) {
  const formats = useApp((s) => s.boot!.formats)
  const many = useApp((s) => s.tables.length > 1)
  const file = (id: string) => () => void attempt(() => save(id))
  const all = (path: string) => () => void attempt(async () => download(await api(path, {})))
  return (
    <Menu align="end" trigger={<button type="button" className="btn btn-primary save"><Download size={15} /><span>Save</span><ChevronDown size={14} className="chevron" /></button>}>
      <MenuLabel>{meta.name} as a table</MenuLabel>
      <MenuItem icon={<FileSpreadsheet size={16} />} note=".xlsx" onSelect={file('xlsx')}>Excel</MenuItem>
      <MenuItem icon={<FileText size={16} />} note=".csv" onSelect={file('csv')}>CSV</MenuItem>
      <div className="menu-chips">{formats.filter((f) => !['xlsx', 'csv'].includes(f.id)).map((f) => <MenuItem key={f.id} onSelect={file(f.id)}>{f.name}</MenuItem>)}</div>
      {many && <MenuItem icon={<FileSpreadsheet size={16} />} onSelect={all('export_all')}>All tables in one Excel file</MenuItem>}
      <MenuLine />
      <MenuItem icon={<ScrollText size={16} />} note=".html" onSelect={file('report')}>Report with charts</MenuItem>
      <MenuItem icon={<NotebookText size={16} />} note=".ipynb" onSelect={file('ipynb')}>Jupyter notebook</MenuItem>
      <MenuItem icon={<FileText size={16} />} note=".py" onSelect={file('py')}>Python script</MenuItem>
      <MenuLine />
      <MenuItem icon={<Save size={16} />} note=".nuqta" onSelect={all('project')}>Whole project</MenuItem>
    </Menu>
  )
}

// ------------------------------------------------------------------ shortcuts

const KEYS: [string, string][] = [['Ctrl K', 'Find any action'], ['Ctrl O', 'Open data'], ['Ctrl Z', 'Undo'], ['Ctrl Shift Z', 'Redo'], ['Ctrl Enter', 'Run SQL or Python'], ['Enter', 'Edit the chosen cell'], ['Arrows', 'Move in the table'], ['?', 'This list']]

function useShortcuts() {
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const s = useApp.getState()
      if (!s.boot) return
      const typing = (e.target as HTMLElement).closest('input, textarea, [contenteditable="true"]')
      const mod = e.ctrlKey || e.metaKey
      const k = e.key.toLowerCase()
      if (mod && k === 'k') set({ dialog: s.dialog === 'palette' ? 'none' : 'palette' })
      else if (mod && k === 'o') set({ dialog: 'open', openTab: 'file' })
      else if (mod && !typing && k === 'z') e.shiftKey ? redo() : undo()
      else if (mod && !typing && k === 'y') redo()
      else if (!typing && !mod && e.key === '?') set({ dialog: 'shortcuts' })
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [])
}

function Shortcuts() {
  const open = useApp((s) => s.dialog === 'shortcuts')
  return <Modal open={open} onClose={() => set({ dialog: 'none' })} title="Keyboard shortcuts"><dl className="keys">{KEYS.map(([k, v]) => <div key={k}><dt>{v}</dt><dd>{k.split(' ').map((x) => <kbd key={x}>{x}</kbd>)}</dd></div>)}</dl></Modal>
}
