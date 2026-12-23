import { useEffect, useRef } from 'react'

const HEIGHTS = [1, 2, 2, 3, 4, 3, 5, 6, 5, 7, 8, 9]
const STEP = 32
const W = HEIGHTS.length * STEP
const H = 9 * STEP + 8
const DOTS = HEIGHTS.flatMap((n, c) => Array.from({ length: n }, (_, r) => ({ c, r, top: r === n - 1 && c === HEIGHTS.length - 1 })))
const noise = (i: number, k: number) => {
  const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453
  return v - Math.floor(v)
}

/** Where dot `i` belongs when the dots form one large nuqta, shown while a file is held over the page. */
const GEM = (() => {
  const out: [number, number][] = []
  for (let k = 0; out.length < DOTS.length; k++) for (let j = 0; j <= k && out.length < DOTS.length; j++) for (const s of k ? [1, -1] : [1]) for (const t of k - j ? [1, -1] : [1]) if (out.length < DOTS.length && !(j === 0 && s === -1)) out.push([W / 2 + s * j * 26, H / 2 + t * (k - j) * 26])
  return out
})()

/**
 * What the app does, as a picture: scattered dots settle into a tidy chart.
 * They make room for the pointer, and gather into one dot while a file is held over them.
 */
export function Scatter({ gather }: { gather: boolean }) {
  const svg = useRef<SVGSVGElement>(null)
  const held = useRef(gather)
  const wake = useRef(() => {})
  held.current = gather
  useEffect(() => wake.current(), [gather])

  useEffect(() => {
    const el = svg.current!
    const shapes = [...el.querySelectorAll('path')]
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const home = (i: number): [number, number] => (held.current ? GEM[i] : [DOTS[i].c * STEP + STEP / 2, H - DOTS[i].r * STEP - STEP / 2])
    const p = DOTS.map((_, i) => {
      const [hx, hy] = home(i)
      return calm ? { x: hx, y: hy, vx: 0, vy: 0, a: 0 } : { x: hx + (noise(i, 1) - 0.5) * 420, y: hy + (noise(i, 2) - 0.7) * 320, vx: 0, vy: 0, a: (noise(i, 3) - 0.5) * 240 }
    })
    const put = () => shapes.forEach((s, i) => s.setAttribute('transform', `translate(${p[i].x.toFixed(2)} ${p[i].y.toFixed(2)}) rotate(${p[i].a.toFixed(1)})`))
    let mouse: [number, number] | null = null
    let frame = 0
    const began = performance.now()
    const tick = (now: number) => {
      let still = true
      for (let i = 0; i < p.length; i++) {
        const d = p[i]
        const [hx, hy] = home(i)
        const wait = now - began < 260 + DOTS[i].c * 60 + DOTS[i].r * 24 && !held.current
        let ax = (hx - d.x) * (wait ? 0 : 0.045)
        let ay = (hy - d.y) * (wait ? 0 : 0.045)
        if (mouse) {
          const dx = d.x - mouse[0]
          const dy = d.y - mouse[1]
          const far = Math.hypot(dx, dy) || 1
          if (far < 70) {
            const push = ((70 - far) / 70) * 2.6
            ax += (dx / far) * push
            ay += (dy / far) * push
          }
        }
        d.vx = (d.vx + ax) * 0.82
        d.vy = (d.vy + ay) * 0.82
        d.x += d.vx
        d.y += d.vy
        d.a *= wait ? 1 : 0.93
        if (wait || Math.abs(d.vx) + Math.abs(d.vy) > 0.02 || Math.abs(hx - d.x) + Math.abs(hy - d.y) > 0.2) still = false
      }
      put()
      frame = still ? 0 : requestAnimationFrame(tick)
    }
    const go = () => {
      if (!frame && !calm) frame = requestAnimationFrame(tick)
      if (calm) {
        p.forEach((d, i) => ([d.x, d.y] = home(i)))
        put()
      }
    }
    wake.current = go
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect()
      mouse = [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H]
      go()
    }
    const leave = () => {
      mouse = null
      go()
    }
    put()
    go()
    if (!calm) {
      el.addEventListener('pointermove', move)
      el.addEventListener('pointerleave', leave)
    }
    return () => {
      cancelAnimationFrame(frame)
      frame = 0
      el.removeEventListener('pointermove', move)
      el.removeEventListener('pointerleave', leave)
    }
  }, [])

  return (
    <svg ref={svg} className="scatter" viewBox={`0 0 ${W} ${H}`} aria-hidden>
      {DOTS.map((d, i) => <path key={i} className={d.top ? 'gold' : ''} d="M11.200-1.200 1.200 11.200-11.200 1.200-1.200-11.200Z" />)}
    </svg>
  )
}
