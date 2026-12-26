import { ArrowRight, ClipboardPaste, Database, FlaskConical, FolderOpen, Link2, Lock } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { api, upload } from '../api'
import { attempt, complain, putMeta, say, set, took, useApp, useMeta } from '../store'
import type { Params } from '../types'
import { MagneticButton, ProgressButton } from '../ui/buttons'
import { Combo, Tabs } from '../ui/controls'
import { Bone, Fault, Modal } from '../ui/feedback'
import { Scatter } from './Scatter'

export async function openFiles(files: Iterable<File>, report: (n: number) => void = () => {}) {
  const list = [...files]
  for (let i = 0; i < list.length; i++) {
    let r
    try {
      r = await upload(list[i], (p) => report((i + p * 0.85) / list.length))
    } catch (e) {
      // One bad file does not stop the others.
      say(list.length > 1 ? `${list[i].name}: ${(e as Error).message}` : (e as Error).message, undefined, 'bad')
      continue
    }
    report((i + 1) / list.length)
    // A file with several sheets asks a question first. The other files wait for the answer.
    if (!(await took(r))) await new Promise<void>((next) => { const stop = useApp.subscribe((s) => { if (!s.choose && !s.trust) { stop(); next() } }) })
  }
}

/** Files can be dropped anywhere in the window. */
export function useDrop() {
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(0)
  useEffect(() => {
    let depth = 0
    const files = (e: DragEvent) => e.dataTransfer?.types.includes('Files')
    const enter = (e: DragEvent) => {
      if (!files(e)) return
      depth++
      setOver(true)
    }
    const leave = (e: DragEvent) => {
      if (files(e) && --depth <= 0) setOver(false)
    }
    const hold = (e: DragEvent) => files(e) && e.preventDefault()
    const drop = async (e: DragEvent) => {
      if (!files(e)) return
      e.preventDefault()
      depth = 0
      setOver(false)
      setBusy(0.04)
      try {
        await openFiles(e.dataTransfer!.files, setBusy)
      } catch (x) {
        complain(x)
      }
      setBusy(0)
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', hold)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', hold)
      window.removeEventListener('drop', drop)
    }
  }, [])
  return { over, busy }
}

export function FilePick({ magnetic }: { magnetic?: boolean }) {
  const accept = useApp((s) => s.boot?.accept)
  const input = useRef<HTMLInputElement>(null)
  const [part, setPart] = useState<number | null>(null)
  const pick = () => part === null && input.current?.click()
  const label = part === null ? <><FolderOpen size={18} aria-hidden />Open a file</> : `Reading ${Math.round(part * 100)}%`
  return (
    <>
      <input ref={input} type="file" multiple hidden accept={[...(accept ?? []), '.nuqta'].join(',')} onChange={async (e) => {
        const files = [...(e.target.files ?? [])]
        e.target.value = ''
        if (!files.length) return
        setPart(0)
        await attempt(() => openFiles(files, setPart))
        setPart(null)
      }} />
      {magnetic ? <MagneticButton className="btn-large" onClick={pick} aria-busy={part !== null}>{label}</MagneticButton> : <button type="button" className="btn btn-primary btn-large" onClick={pick} aria-busy={part !== null}><span className="btn-in">{label}</span></button>}
    </>
  )
}

export function Start({ over }: { over: boolean }) {
  const samples = useApp((s) => s.boot!.samples)
  const [busy, setBusy] = useState('')
  const sample = async (id: string) => {
    if (busy) return
    setBusy(id)
    await attempt(async () => took(await api('sample', { id })))
    setBusy('')
  }
  return (
    <main className="start">
      <div className="start-main">
        <motion.div className="start-text" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.2, 0.8, 0.2, 1] }}>
          <h1>{over ? 'Let go to open it' : 'From messy file to clear answer'}</h1>
          <p>Drop a CSV, Excel, JSON, Parquet, SQLite or SPSS file anywhere on this page. Clean it, chart it and question it with buttons.</p>
          <div className="start-go"><FilePick magnetic /><div className="start-more">
            <button type="button" className="link" onClick={() => set({ dialog: 'open', openTab: 'paste' })}><ClipboardPaste size={15} />Paste cells</button>
            <button type="button" className="link" onClick={() => set({ dialog: 'open', openTab: 'link' })}><Link2 size={15} />Web link</button>
            <button type="button" className="link" onClick={() => set({ dialog: 'open', openTab: 'db' })}><Database size={15} />Database</button>
          </div></div>
          <p className="private"><Lock size={14} aria-hidden />Your data stays on the computer that runs Nuqta.</p>
        </motion.div>
        <Scatter gather={over} />
      </div>
      <section className="start-samples" aria-label="Sample data">
        <h2>No file at hand? Practise on one of these</h2>
        <ul>{samples.map((s) => (
          <li key={s.id}><button type="button" aria-busy={busy === s.id} onClick={() => sample(s.id)}><b>{s.name}</b><span>{s.about}</span><em>{busy === s.id ? 'Opening' : s.size}<ArrowRight size={15} aria-hidden /></em></button></li>
        ))}</ul>
      </section>
    </main>
  )
}

export function OpenDialog() {
  const open = useApp((s) => s.dialog === 'open')
  const tab = useApp((s) => s.openTab)
  const samples = useApp((s) => s.boot!.samples)
  const [text, setText] = useState('')
  const [url, setUrl] = useState('')
  const [db, setDb] = useState<Record<string, string>>({ kind: 'postgresql', host: '', port: '', database: '', user: '', password: '', table: '', query: '' })
  const [names, setNames] = useState<string[] | null>(null)
  const [fault, setFault] = useState('')
  useEffect(() => setFault(''), [tab, open])
  const run = (work: () => Promise<any>) => async () => {
    setFault('')
    try {
      return await took(await work())
    } catch (e) {
      setFault((e as Error).message)
      throw e
    }
  }
  const field = (k: string, label: string, more: object = {}) => <label className="field"><span className="field-label">{label}</span><input className="input" value={db[k]} autoComplete="off" onChange={(e) => { setDb({ ...db, [k]: e.target.value }); if (k !== 'query') setNames(null) }} {...more} /></label>
  return (
    <Modal open={open} onClose={() => set({ dialog: 'none' })} title="Open data" className="wide">
      <Tabs label="Where is it" value={tab} onChange={(v) => set({ openTab: v })} options={[{ value: 'file', label: <><FolderOpen size={15} />File</> }, { value: 'paste', label: <><ClipboardPaste size={15} />Paste</> }, { value: 'link', label: <><Link2 size={15} />Link</> }, { value: 'db', label: <><Database size={15} />Database</> }, { value: 'sample', label: <><FlaskConical size={15} />Sample</> }]} />
      <motion.div key={tab} className="open-pane" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
        {tab === 'file' && <div className="dropzone"><p>Drop files here, or choose them. Several at once is fine.</p><FilePick /><p className="field-help">CSV, TSV, Excel (xlsx, xls, xlsb), OpenDocument, JSON, Parquet, Feather, SQLite, DuckDB, SPSS, Stata, SAS, XML, HTML, ZIP and saved Nuqta projects.</p></div>}
        {tab === 'paste' && (
          <>
            <label className="field"><span className="field-label">Cells, CSV or JSON</span><textarea className="input mono" rows={9} value={text} placeholder={'name, city, amount\nSana, Lahore, 300\nAli, Karachi, 450'} onChange={(e) => setText(e.target.value)} /></label>
            <p className="field-help">Copy cells in Excel or Google Sheets and paste them here. The first line should hold the column names.</p>
            <footer className="modal-foot"><ProgressButton onRun={run(() => api('paste', { text }))} busy="Reading" done="Opened">Make a table</ProgressButton></footer>
          </>
        )}
        {tab === 'link' && (
          <>
            <label className="field"><span className="field-label">Address of the file</span><input className="input" type="url" value={url} placeholder="https://example.com/data.csv" onChange={(e) => setUrl(e.target.value)} /></label>
            <p className="field-help">Google Sheets links work when the sheet is shared with anyone who has the link.</p>
            <footer className="modal-foot"><ProgressButton onRun={run(() => api('url', { url }))} busy="Downloading" done="Opened">Open link</ProgressButton></footer>
          </>
        )}
        {tab === 'db' && (
          <>
            <Tabs label="Database type" value={db.kind} onChange={(kind) => setDb({ ...db, kind })} options={[{ value: 'postgresql', label: 'PostgreSQL' }, { value: 'mysql', label: 'MySQL' }, { value: 'mariadb', label: 'MariaDB' }]} />
            <div className="form-grid">{field('host', 'Server', { placeholder: 'localhost' })}{field('port', 'Port', { placeholder: db.kind === 'postgresql' ? '5432' : '3306', inputMode: 'numeric' })}{field('database', 'Database')}{field('user', 'User name')}{field('password', 'Password', { type: 'password' })}</div>
            {names && (
              <>
                <div className="field"><div className="field-label">Table</div><Combo label="Table" value={db.table} options={names.map((n) => ({ value: n, label: n }))} onChange={(table) => setDb({ ...db, table })} placeholder={names.length ? 'Choose a table' : 'This database has no tables'} /></div>
                <label className="field"><span className="field-label">Or a query<i>optional</i></span><textarea className="input mono" rows={3} value={db.query} placeholder="SELECT * FROM orders WHERE year = 2025" onChange={(e) => setDb({ ...db, query: e.target.value })} /></label>
              </>
            )}
            <p className="field-help">The password is used once and never saved.</p>
            <footer className="modal-foot">{names
              ? <ProgressButton key="get" onRun={run(() => api('db/import', { ...db, name: db.query ? '' : db.table }))} busy="Copying" done="Opened">Open the table</ProgressButton>
              : <ProgressButton key="ask" onRun={async () => {
                setFault('')
                try {
                  setNames((await api('db/tables', db)).tables)
                } catch (e) {
                  setFault((e as Error).message)
                  throw e
                }
              }} busy="Connecting" done="Connected">Connect</ProgressButton>}</footer>
          </>
        )}
        {tab === 'sample' && <ul className="sample-list">{samples.map((s) => <li key={s.id}><button type="button" onClick={() => attempt(async () => took(await api('sample', { id: s.id })))}><b>{s.name}</b><span>{s.about}</span><em>{s.size}<ArrowRight size={15} aria-hidden /></em></button></li>)}</ul>}
        {fault && <Fault>{fault}</Fault>}
      </motion.div>
    </Modal>
  )
}

/** Several sheets or tables in one file: ask which ones. */
export function ChooseDialog() {
  const choose = useApp((s) => s.choose)
  const [on, setOn] = useState<string[]>([])
  useEffect(() => setOn(choose ? [choose.choices[0]] : []), [choose])
  if (!choose) return null
  const n = on.length
  return (
    <Modal open onClose={() => set({ choose: null })} title={`Which ${choose.label}s do you need?`} about={`${choose.name} has ${choose.choices.length} ${choose.label}s. Each one opens as its own table.`}>
      <div className="picker-bar"><span className="soft">{n} chosen</span><button type="button" className="link" onClick={() => setOn(choose.choices)}>All</button><button type="button" className="link" onClick={() => setOn([])}>None</button></div>
      <div className="chips scroll tall">{choose.choices.map((c) => <button key={c} type="button" className="chip" aria-pressed={on.includes(c)} onClick={() => setOn(on.includes(c) ? on.filter((x) => x !== c) : [...on, c])}>{c}</button>)}</div>
      <footer className="modal-foot"><ProgressButton disabled={!n} onRun={() => attempt(async () => took(await api('open', { token: choose.token, choices: choose.choices.filter((c) => on.includes(c)) })))} busy="Reading" done="Opened">Open {n || ''} {n === 1 ? choose.label : `${choose.label}s`}</ProgressButton></footer>
    </Modal>
  )
}

export function TrustDialog() {
  const trust = useApp((s) => s.trust)
  if (!trust) return null
  return (
    <Modal open onClose={() => set({ trust: null })} title="Do you trust this file?" about={trust.code ? `${trust.name} has steps written in Python. They will run on this computer.` : `${trust.name} was made on another computer. Projects contain code that runs on this one, so open it only if you know who sent it.${useApp.getState().tables.length ? ' It will replace the tables that are open now.' : ''}`}>
      {trust.code?.map((c, i) => <pre key={i}>{c}</pre>)}
      <footer className="modal-foot"><button type="button" className="btn btn-quiet" onClick={() => set({ trust: null })}>Cancel</button><ProgressButton onRun={() => attempt(trust.run)} busy="Opening" done="Opened">{trust.code ? 'Run it' : 'Open it'}</ProgressButton></footer>
    </Modal>
  )
}

interface Top { kind: 'text' | 'excel' | 'other'; rows: { line: number; cells: string[] }[]; settings: Params; choices: string[] }

const ENCODINGS = [['utf-8', 'Unicode (UTF-8)'], ['utf-16', 'Unicode (UTF-16)'], ['cp1252', 'Western (Windows 1252)'], ['cp1256', 'Arabic and Urdu (Windows 1256)'], ['cp1250', 'Central European (Windows 1250)'], ['cp1251', 'Cyrillic (Windows 1251)'], ['latin-1', 'Western (Latin 1)'], ['gb18030', 'Chinese (GB 18030)'], ['shift_jis', 'Japanese (Shift JIS)']]

/** Read the original file again: the user points at the row that holds the names. */
export function SourceDialog() {
  const meta = useMeta()
  const open = useApp((s) => s.dialog === 'source') && !!meta
  const [top, setTop] = useState<Top | null>(null)
  const [mine, setMine] = useState<Params>({})
  const [fault, setFault] = useState('')
  useEffect(() => {
    if (open) return
    setTop(null)
    setMine({})
    setFault('')
  }, [open])
  useEffect(() => {
    if (!open) return
    let on = true
    api<Top>(`tables/${meta!.id}/source`, { options: mine }).then((t) => on && (setTop(t), setFault('')), (e) => on && setFault(e.message))
    return () => void (on = false)
  }, [open, meta?.id, mine.delimiter, mine.encoding, mine.choice]) // eslint-disable-line
  if (!meta) return null
  const now: Params = { ...top?.settings, ...Object.fromEntries(Object.entries(mine).filter(([, v]) => v != null)) }
  const put = (p: Params) => setMine((m) => ({ ...m, ...p }))
  const width = Math.max(1, ...(top?.rows ?? []).map((r) => r.cells.length))
  const row = now.header === false ? 0 : Number(now.header_row)
  const read = () => attempt(async () => {
    const r = await api(`tables/${meta.id}/reload`, { options: { ...now, header: row > 0, header_row: row || '' } })
    putMeta(r.table)
    set({ dialog: 'none' })
    say(r.skipped.length ? `Read again. These steps no longer fit and were left out: ${r.skipped.map((x: { title: string }) => x.title).join(', ')}.` : r.done ? 'Read again, and your steps were repeated.' : 'Read again.')
  })
  return (
    <Modal open={open} onClose={() => set({ dialog: 'none' })} title={`How to read ${meta.source.shown}`} className="wide">
      {fault && <Fault>{fault}</Fault>}
      {!top && !fault && <div className="stack"><Bone h={34} r={8} /><Bone h={210} r={10} /></div>}
      {top?.kind === 'other' && <p className="soft">This type of file carries its own column names and types, so there is nothing to set.</p>}
      {top && top.kind !== 'other' && (
        <div className="fields">
          {top.kind === 'excel' && top.choices.length > 1 && <div className="field"><div className="field-label">Sheet</div><Combo label="Sheet" value={now.choice} options={top.choices.map((c) => ({ value: c, label: c }))} onChange={(choice) => setMine({ choice, header_row: null, header: null })} /></div>}
          {top.kind === 'text' && (
            <>
              <div className="field"><div className="field-label">Cells are separated by</div><Tabs label="Cells are separated by" value={now.delimiter} onChange={(delimiter) => put({ delimiter, header_row: null, header: null })} options={[{ value: ',', label: 'Comma' }, { value: ';', label: 'Semicolon' }, { value: '\t', label: 'Tab' }, { value: '|', label: 'Bar' }, { value: ' ', label: 'Space' }]} /></div>
              <div className="form-grid even">
                <div className="field"><div className="field-label">Decimals look like</div><Tabs label="Decimals look like" value={now.decimal} onChange={(decimal) => put({ decimal })} options={[{ value: '.', label: '1,234.50' }, { value: ',', label: '1.234,50' }]} /></div>
                <div className="field"><div className="field-label">Text encoding</div><Combo label="Text encoding" value={String(now.encoding).replace('utf-8-sig', 'utf-8')} options={ENCODINGS.map(([value, label]) => ({ value, label }))} onChange={(encoding) => put({ encoding })} /></div>
              </div>
            </>
          )}
          <div className="field">
            <div className="field-label">Click the row with the column names</div>
            <div className="sheet small pick-row" role="radiogroup" aria-label="Row with the column names">
              <table><tbody>{top.rows.map((r) => (
                <tr key={r.line} data-on={r.line === row} data-above={r.line < row} onClick={() => put({ header: true, header_row: r.line })}>
                  <td className="no"><button type="button" role="radio" aria-checked={r.line === row} aria-label={`Row ${r.line}: ${r.cells.filter(Boolean).slice(0, 4).join(', ')}`}><span className="dot" />{r.line}</button></td>
                  {Array.from({ length: width }, (_, i) => <td key={i}>{r.cells[i] ?? ''}</td>)}
                </tr>
              ))}</tbody></table>
            </div>
            <label className="check"><input type="checkbox" checked={row === 0} onChange={(e) => put({ header: !e.target.checked, header_row: e.target.checked ? null : top.rows[0]?.line })} />The file has no column names</label>
          </div>
          <footer className="modal-foot"><button type="button" className="btn btn-quiet" onClick={() => set({ dialog: 'none' })}>Cancel</button><ProgressButton onRun={read} busy="Reading" done="Done">Read again</ProgressButton></footer>
        </div>
      )}
    </Modal>
  )
}
