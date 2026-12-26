import { CircleAlert, X } from 'lucide-react'
import { animate, AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { Dialog } from 'radix-ui'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { drop, useApp, type Toast } from '../store'
import type { Sheet } from '../types'
import { cellText } from '../format'
import { KindIcon } from '../icons'

/** Number ticker. Counts to the new value; screen readers only hear the final one. */
export function Ticker({ value, format = (v: number) => Math.round(v).toLocaleString('en-US') }: { value: number; format?: (v: number) => string }) {
  const ref = useRef<HTMLSpanElement>(null)
  const from = useRef(value)
  const calm = useReducedMotion()
  useEffect(() => {
    if (calm || from.current === value) {
      if (ref.current) ref.current.textContent = format(value)
      from.current = value
      return
    }
    const run = animate(from.current, value, { duration: 0.7, ease: [0.2, 0.8, 0.2, 1], onUpdate: (v) => ref.current && (ref.current.textContent = format(v)) })
    from.current = value
    return () => run.stop()
  }, [value, calm]) // eslint-disable-line
  return <span className="ticker"><span ref={ref} aria-hidden>{format(from.current)}</span><span className="sr">{format(value)}</span></span>
}

/** Skeleton handoff. Placeholder and content share one grid cell, so nothing jumps when data lands. */
export function Handoff({ ready, skeleton, children, className = '' }: { ready: boolean; skeleton: ReactNode; children: ReactNode; className?: string }) {
  const [gone, setGone] = useState(ready)
  useEffect(() => {
    if (!ready) return setGone(false)
    const t = setTimeout(() => setGone(true), 260)
    return () => clearTimeout(t)
  }, [ready])
  return (
    <div className={`handoff ${className}`} aria-busy={!ready}>
      {!gone && <div className="handoff-skeleton" data-leaving={ready} aria-hidden>{skeleton}</div>}
      {ready && <div className="handoff-content">{children}</div>}
    </div>
  )
}
export const Bone = ({ w = '100%', h = 14, r }: { w?: number | string; h?: number | string; r?: number }) => <span className="bone" style={{ width: w, height: h, borderRadius: r }} />

/** Data health as a nuqta that fills up. */
export function Gem({ score, size = 104 }: { score: number; size?: number }) {
  const level = 100 - score
  const tone = score >= 95 ? 'good' : score >= 75 ? 'fair' : 'poor'
  return (
    <div className="gem" data-tone={tone} style={{ width: size, height: size }} role="img" aria-label={`Data health ${score} out of 100`}>
      <svg viewBox="0 0 100 100" aria-hidden>
        <defs><clipPath id="gem-shape"><path d="M50 3Q53 3 55 5L95 45Q100 50 95 55L55 95Q50 100 45 95L5 55Q0 50 5 45L45 5Q47 3 50 3Z" /></clipPath></defs>
        <g clipPath="url(#gem-shape)">
          <rect className="gem-empty" width="100" height="100" />
          <g className="gem-level" style={{ transform: `translateY(${level}%)` }}>
            <path className="gem-wave back" d="M-100 4q12.500-7 25 0t25 0 25 0 25 0 25 0 25 0 25 0 25 0V110H-100Z" />
            <path className="gem-wave" d="M-100 4q12.500-7 25 0t25 0 25 0 25 0 25 0 25 0 25 0 25 0V110H-100Z" />
          </g>
        </g>
      </svg>
      <b><Ticker value={score} /></b>
    </div>
  )
}

const LIFE = { ok: 5200, bad: 9000 }

function Message({ t, front }: { t: Toast; front: boolean }) {
  const [hover, setHover] = useState(false)
  return (
    <motion.li layout className={`toast ${t.tone}`} role={t.tone === 'bad' ? 'alert' : 'status'} onHoverStart={() => setHover(true)} onHoverEnd={() => setHover(false)}
      initial={{ opacity: 0, y: 24, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.96, transition: { duration: 0.14 } }}
      transition={{ type: 'spring', stiffness: 420, damping: 32 }} drag="x" dragConstraints={{ left: 0, right: 0 }} dragElastic={0.5} onDragEnd={(_, i) => Math.abs(i.offset.x) > 90 && drop(t.id)}>
      {t.tone === 'bad' && <CircleAlert size={16} aria-hidden />}
      <span>{t.text}</span>
      {t.undo && <button type="button" onClick={() => { t.undo!(); drop(t.id) }}>Undo</button>}
      <button type="button" className="toast-x" aria-label="Dismiss" onClick={() => drop(t.id)}><X size={14} /></button>
      <i className="toast-time" style={{ animationDuration: `${LIFE[t.tone]}ms`, animationPlayState: hover ? 'paused' : 'running' }} onAnimationEnd={() => drop(t.id)} data-front={front} aria-hidden />
    </motion.li>
  )
}

export function Toasts() {
  const toasts = useApp((s) => s.toasts)
  return <ul className="toasts" aria-live="polite"><AnimatePresence mode="popLayout">{toasts.map((t, i) => <Message key={t.id} t={t} front={i === toasts.length - 1} />)}</AnimatePresence></ul>
}

export function Modal({ open, onClose, title, about, children, className = '' }: { open: boolean; onClose: () => void; title: string; about?: string; children: ReactNode; className?: string }) {
  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className={`modal ${className}`} onOpenAutoFocus={(e) => { const box = e.currentTarget as HTMLElement; if (!box.querySelector('input:not([type=file]), textarea')) { e.preventDefault(); box.focus() } }} {...(about ? {} : { 'aria-describedby': undefined })}>
          <header>
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close className="icon-btn" aria-label="Close"><X size={17} /></Dialog.Close>
          </header>
          {about && <Dialog.Description className="soft">{about}</Dialog.Description>}
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

/** A plain table for results that already fit on the screen. */
export function DataTable({ sheet, max = 200 }: { sheet: Sheet; max?: number }) {
  const rows = sheet.rows.slice(0, max)
  return (
    <div className="sheet" tabIndex={0} role="region" aria-label={sheet.title ?? 'Result'}>
      <table>
        <thead><tr>{sheet.columns.map((c, i) => <th key={i} className={c.kind === 'number' ? 'n' : ''}><span><KindIcon kind={c.kind} size={12} />{c.name}</span></th>)}</tr></thead>
        <tbody>{rows.map((r, i) => (
          <tr key={i}>{r.map((v, j) => <td key={j} className={sheet.columns[j].kind === 'number' ? 'n' : ''}>{v === null ? <span className="gap">missing</span> : sheet.columns[j].kind === 'number' && typeof v === 'number' ? v.toLocaleString('en-US', { maximumFractionDigits: 4 }) : cellText(v)}</td>)}</tr>
        ))}</tbody>
      </table>
    </div>
  )
}

export function Fault({ children }: { children: ReactNode }) {
  return <p className="fault" role="alert"><CircleAlert size={16} aria-hidden /><span>{children}</span></p>
}
