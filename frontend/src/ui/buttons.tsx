import { Check, Copy } from 'lucide-react'
import { motion, useMotionValue, useReducedMotion, useSpring, useTransform } from 'motion/react'
import { useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'

type Native = Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'onClick'>

/** The two small jolts used after a failed action. Restarting needs the element, not state. */
export function shake(el: HTMLElement | null) {
  if (!el || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  el.animate([0, -7, 6, -4, 3, -1, 0].map((x) => ({ transform: `translateX(${x}px)` })), { duration: 380, easing: 'ease-out' })
}

/**
 * Button to progress. The button keeps its size, fills while it works, then draws a tick.
 * `onRun` may report real progress (0 to 1). Without reports the bar eases towards the end.
 */
export function ProgressButton({ onRun, children, busy, done, tone = 'primary', className = '', ...rest }: Native & {
  onRun: (report: (part: number) => void) => Promise<unknown>
  children: ReactNode
  busy: string
  done: string
  tone?: 'primary' | 'quiet' | 'gold'
}) {
  const [state, setState] = useState<'idle' | 'busy' | 'done'>('idle')
  const bar = useRef<HTMLSpanElement>(null)
  const self = useRef<HTMLButtonElement>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => void (alive.current = false)
  }, [])

  const run = async () => {
    if (state !== 'idle') return
    setState('busy')
    let part = 0
    let real = false
    let frame = 0
    const began = performance.now()
    const paint = () => {
      if (!real) part = 0.9 * (1 - Math.exp(-(performance.now() - began) / 1100))
      if (bar.current) bar.current.style.transform = `scaleX(${part})`
      frame = requestAnimationFrame(paint)
    }
    frame = requestAnimationFrame(paint)
    try {
      const result = await onRun((p) => {
        real = true
        part = p
      })
      cancelAnimationFrame(frame)
      if (!alive.current) return
      if (result === false) return setState('idle')
      if (bar.current) bar.current.style.transform = 'scaleX(1)'
      setState('done')
      setTimeout(() => alive.current && setState('idle'), 1100)
    } catch {
      cancelAnimationFrame(frame)
      if (!alive.current) return
      setState('idle')
      shake(self.current)
    }
  }

  return (
    <button ref={self} type="button" className={`btn btn-${tone} progress ${className}`} data-state={state} aria-busy={state === 'busy'} onClick={run} {...rest}>
      <span className="progress-bar" ref={bar} aria-hidden />
      <span className="progress-labels">
        <span className="progress-label" data-on={state === 'idle'}>{children}</span>
        <span className="progress-label" data-on={state === 'busy'} aria-hidden={state !== 'busy'}>{busy}</span>
        <span className="progress-label" data-on={state === 'done'} aria-hidden={state !== 'done'}>
          <svg className="tick" viewBox="0 0 16 16" width="15" height="15" aria-hidden><path d="M3 8.6 6.4 12 13 4.8" pathLength={1} /></svg>
          {done}
        </span>
      </span>
    </button>
  )
}

/** Magnetic button. It leans towards a nearby mouse and springs home. Touch and reduced motion leave it still. */
export function MagneticButton({ children, onClick, className = '', ...rest }: Native & { children: ReactNode; onClick: () => void }) {
  const ref = useRef<HTMLButtonElement>(null)
  const calm = useReducedMotion()
  const x = useSpring(useMotionValue(0), { stiffness: 220, damping: 16, mass: 0.6 })
  const y = useSpring(useMotionValue(0), { stiffness: 220, damping: 16, mass: 0.6 })
  const lx = useTransform(x, (v) => v * 0.35)
  const ly = useTransform(y, (v) => v * 0.35)

  useEffect(() => {
    if (calm || !matchMedia('(hover: hover) and (pointer: fine)').matches) return
    const FIELD = 90
    const move = (e: PointerEvent) => {
      const el = ref.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const cx = r.left - x.get() + r.width / 2
      const cy = r.top - y.get() + r.height / 2
      const dx = e.clientX - cx
      const dy = e.clientY - cy
      const near = Math.abs(dx) < r.width / 2 + FIELD && Math.abs(dy) < r.height / 2 + FIELD
      x.set(near ? dx * 0.26 : 0)
      y.set(near ? dy * 0.34 : 0)
    }
    const home = () => {
      x.set(0)
      y.set(0)
    }
    window.addEventListener('pointermove', move, { passive: true })
    document.addEventListener('pointerleave', home)
    return () => {
      window.removeEventListener('pointermove', move)
      document.removeEventListener('pointerleave', home)
    }
  }, [calm, x, y])

  return (
    <motion.button ref={ref} type="button" className={`btn btn-primary ${className}`} style={{ x, y }} whileTap={{ scale: 0.97 }} onClick={onClick} {...(rest as object)}>
      <motion.span className="btn-in" style={{ x: lx, y: ly }}>{children}</motion.span>
    </motion.button>
  )
}

/**
 * Hold to confirm. Releasing early drains the fill. A short press arms the button instead, and a
 * second press confirms, so people who cannot hold a button can still use it.
 */
export function HoldButton({ onConfirm, children, hold = 'Keep holding', className = '', ms = 850, ...rest }: Native & { onConfirm: () => void; children: ReactNode; hold?: string; ms?: number }) {
  const fill = useRef<HTMLSpanElement>(null)
  const st = useRef({ part: 0, down: false, frame: 0, last: 0, since: 0, armed: false })
  const [phase, setPhase] = useState<'idle' | 'holding' | 'armed'>('idle')
  const confirm = useRef(onConfirm)
  confirm.current = onConfirm

  const loop = useCallback((now: number) => {
    const s = st.current
    const dt = now - s.last
    s.last = now
    s.part = Math.min(1, Math.max(0, s.part + (s.down ? dt / ms : -dt / 260)))
    if (fill.current) fill.current.style.clipPath = `inset(0 ${(1 - s.part) * 100}% 0 0)`
    if (s.part >= 1) {
      s.down = false
      s.part = 0
      s.armed = false
      if (fill.current) fill.current.style.clipPath = 'inset(0 100% 0 0)'
      setPhase('idle')
      confirm.current()
      return
    }
    if (s.down || s.part > 0) s.frame = requestAnimationFrame(loop)
  }, [ms])

  const press = () => {
    const s = st.current
    if (s.down) return
    if (s.armed) {
      s.armed = false
      setPhase('idle')
      confirm.current()
      return
    }
    cancelAnimationFrame(s.frame)
    s.down = true
    s.since = s.last = performance.now()
    setPhase('holding')
    s.frame = requestAnimationFrame(loop)
  }
  const release = (arm: boolean) => {
    const s = st.current
    if (!s.down) return
    s.down = false
    if (arm && performance.now() - s.since < 260) {
      s.armed = true
      setPhase('armed')
      setTimeout(() => {
        s.armed = false
        setPhase((p) => (p === 'armed' ? 'idle' : p))
      }, 3200)
    } else setPhase('idle')
  }
  useEffect(() => () => cancelAnimationFrame(st.current.frame), [])

  const label = phase === 'armed' ? 'Press again' : phase === 'holding' ? hold : children
  return (
    <button type="button" className={`btn btn-danger hold ${className}`} data-phase={phase}
      onPointerDown={(e) => {
        if (e.button) return
        e.currentTarget.setPointerCapture(e.pointerId)
        press()
      }}
      onPointerUp={() => release(true)} onPointerCancel={() => release(false)} onBlur={() => release(false)}
      onKeyDown={(e) => {
        if ((e.key === 'Enter' || e.key === ' ') && !e.repeat) {
          e.preventDefault()
          press()
        }
      }}
      onKeyUp={(e) => (e.key === 'Enter' || e.key === ' ') && release(true)}
      onContextMenu={(e) => e.preventDefault()} {...rest}>
      <span className="hold-size"><span className="btn-in" aria-hidden>{children}</span><span className="btn-in">{label}</span></span>
      <span className="hold-fill" ref={fill} aria-hidden><span className="btn-in">{label}</span></span>
    </button>
  )
}

/** Copy, then show a tick for two seconds. */
export function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [ok, setOk] = useState(false)
  const timer = useRef(0)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      const t = document.createElement('textarea')
      t.value = text
      document.body.append(t)
      t.select()
      document.execCommand('copy')
      t.remove()
    }
    setOk(true)
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setOk(false), 2000)
  }
  return (
    <button type="button" className="btn btn-quiet btn-small copy" data-ok={ok} onClick={copy}>
      <span className="swap" aria-hidden><Copy size={14} /><Check size={14} /></span>
      <span aria-live="polite">{ok ? 'Copied' : label}</span>
    </button>
  )
}

/** Pin to the dashboard. The diamond fills like a glass when pressed. */
export function PinButton({ pinned, onToggle, label = 'Add to dashboard' }: { pinned: boolean; onToggle: () => void; label?: string }) {
  return (
    <button type="button" className="btn btn-quiet pin" aria-pressed={pinned} onClick={onToggle}>
      <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden>
        <defs><clipPath id="pin-shape"><path d="M12 2 22 12 12 22 2 12Z" /></clipPath></defs>
        <g clipPath="url(#pin-shape)"><path className="pin-liquid" d="M-24 4q6-3 12 0t12 0 12 0 12 0 12 0V30H-24Z" /></g>
        <path className="pin-edge" d="M12 2 22 12 12 22 2 12Z" />
      </svg>
      {pinned ? 'On the dashboard' : label}
    </button>
  )
}
