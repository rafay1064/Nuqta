import type { ReactNode } from 'react'

/** A small drawing of each chart type. `a` is the main ink, `b` the accent, `l` a line. */
const bars = (hs: number[], hit = -1) => hs.map((h, i) => <rect key={i} className={i === hit ? 'b' : 'a'} x={4 + (i * 40) / hs.length} y={26 - h} width={Math.max(2, 40 / hs.length - 2)} height={h} rx="1" />)
const dots = (ps: [number, number, number?][], cls = 'a') => ps.map(([x, y, r], i) => <circle key={i} className={cls} cx={x} cy={y} r={r ?? 1.8} />)
const cells = (nx: number, ny: number, tone: (x: number, y: number) => number) => Array.from({ length: nx * ny }, (_, i) => {
  const x = i % nx
  const y = Math.floor(i / nx)
  return <rect key={i} className="a" x={4 + (x * 40) / nx} y={3 + (y * 24) / ny} width={40 / nx - 1} height={24 / ny - 1} rx=".8" opacity={tone(x, y)} />
})
const hash = (x: number, y: number) => ((x * 73 + y * 179 + x * y * 31) % 97) / 97

const G: Record<string, ReactNode> = {
  bar: bars([12, 20, 9, 16, 23], 4),
  lollipop: [10, 19, 13, 22, 16].map((h, i) => <g key={i}><path className="l" d={`M${8 + i * 8} 26V${26 - h}`} /><circle className={i === 3 ? 'b' : 'a'} cx={8 + i * 8} cy={26 - h} r="2.6" /></g>),
  pareto: <>{bars([22, 13, 8, 5, 3])}<path className="l b" d="M8 14 16 9 24 6 32 4.500 40 4" /></>,
  waterfall: <><rect className="a" x="4" y="16" width="7" height="10" rx="1" /><rect className="a" x="13" y="9" width="7" height="7" rx="1" /><rect className="a" x="22" y="5" width="7" height="4" rx="1" opacity=".5" /><rect className="b" x="34" y="5" width="8" height="21" rx="1" /></>,
  line: <path className="l" d="M4 21 12 14 20 17 28 8 36 11 44 4" />,
  area: <><path className="a" d="M4 26V18L16 14 28 17 44 11V26Z" /><path className="b" d="M4 18V12L16 7 28 10 44 4V11L28 17 16 14Z" /></>,
  calendar: cells(10, 5, (x, y) => 0.15 + hash(x, y) * 0.85),
  hist: bars([3, 7, 14, 22, 19, 11, 6, 3]),
  kde: <><path className="a" opacity=".35" d="M4 26C14 26 14 6 22 6S30 26 42 26Z" /><path className="l" d="M4 26C14 26 14 6 22 6S30 26 42 26" /><path className="l b" d="M12 26C22 26 24 12 31 12S38 26 44 26" /></>,
  box: [8, 22, 36].map((x, i) => <g key={x}><path className="l thin" d={`M${x} ${[4, 8, 3][i]}V${[24, 26, 21][i]}`} /><rect className={i === 1 ? 'b' : 'a'} x={x - 4} y={[9, 13, 7][i]} width="8" height={[9, 8, 8][i]} rx="1" /></g>),
  violin: <><path className="a" d="M12 3C16 10 20 12 19 17S14 23 12 27C10 23 6 22 5 17S8 10 12 3Z" /><path className="b" d="M34 5C36 9 42 11 41 15S36 21 34 26C32 21 28 19 27 15S32 9 34 5Z" /></>,
  strip: dots([[8, 8], [10, 14], [7, 18], [9, 22], [23, 6], [25, 10], [22, 13], [24, 17], [38, 12], [40, 16], [37, 20], [39, 24]]),
  ridge: <><path className="a" d="M4 11C14 11 15 2 20 2S27 11 44 11Z" opacity=".5" /><path className="a" d="M4 19C16 19 20 9 25 9S33 19 44 19Z" opacity=".75" /><path className="b" d="M4 27C12 27 14 16 19 16S28 27 44 27Z" /></>,
  ecdf: <path className="l" d="M4 26H9V22H14V17H19V11H25V7H33V5H44" />,
  scatter: <>{dots([[8, 21], [12, 18], [15, 22], [19, 14], [23, 17], [27, 11], [30, 14], [35, 7], [39, 9]])}<path className="l b" d="M6 24 42 5" /></>,
  hexbin: [[10, 8, 0.3], [18, 8, 0.6], [26, 8, 0.4], [14, 15, 0.7], [22, 15, 1], [30, 15, 0.7], [18, 22, 0.5], [26, 22, 0.8], [34, 22, 0.3]].map(([x, y, o]) => <path key={`${x}${y}`} className="a" opacity={o} d={`M${x} ${y - 4}l3.500 2v4l-3.500 2-3.500-2v-4z`} />),
  density2d: <><ellipse className="a" opacity=".25" cx="24" cy="15" rx="19" ry="11" /><ellipse className="a" opacity=".5" cx="25" cy="14" rx="12" ry="7" /><ellipse className="b" cx="26" cy="13" rx="5" ry="3" /></>,
  joint: <>{dots([[8, 22], [13, 18], [18, 20], [22, 15], [27, 17], [31, 13]])}<g>{[2, 5, 6, 4, 2].map((h, i) => <rect key={i} className="b" x={6 + i * 6} y={8 - h} width="5" height={h} />)}</g>{[2, 5, 7, 4].map((h, i) => <rect key={i} className="b" x="37" y={11 + i * 4} width={h} height="3" />)}</>,
  pair: [0, 1, 2].map((r) => [0, 1, 2].map((c) => <g key={`${r}${c}`}><rect className="a" opacity=".16" x={5 + c * 13} y={2 + r * 9} width="12" height="8" rx="1" />{r === c ? <path className="b" d={`M${6 + c * 13} ${10 + r * 9}q5-12 10 0z`} /> : dots([[8 + c * 13, 7 + r * 9, 0.9], [11 + c * 13, 5 + r * 9, 0.9], [14 + c * 13, 6 + r * 9, 0.9]])}</g>)),
  scatter3d: <><path className="l thin" d="M20 3V17L5 26M20 17 43 23" />{dots([[17, 13], [24, 9], [29, 14], [34, 11]])}{dots([[25, 17], [32, 18]], 'b')}</>,
  pie: <><path className="a" d="M24 15V3A12 12 0 1 1 13.600 21Z" /><path className="b" d="M22 14 11.600 20A12 12 0 0 1 22 2Z" /></>,
  facets: [0, 1, 2, 3].map((k) => <g key={k} transform={`translate(${5 + (k % 2) * 20} ${2 + Math.floor(k / 2) * 13})`}><rect className="a" opacity=".14" width="18" height="11" rx="1" />{[4, 8, 6, 3].map((h, i) => <rect key={i} className={k === 1 ? 'b' : 'a'} x={2 + i * 4} y={11 - ((h * (k + 2)) % 9) - 1} width="3" height={((h * (k + 2)) % 9) + 1} />)}</g>),
  corr: cells(5, 5, (x, y) => (x > y ? 0 : x === y ? 1 : 0.2 + hash(x + 3, y + 1) * 0.6)),
  heatmap: cells(7, 4, (x, y) => 0.15 + hash(x + 2, y + 5) * 0.85),
  missing: [0, 1, 2, 3, 4].map((r) => <g key={r}><rect className="a" opacity=".22" x="4" y={3 + r * 5} width="40" height="4" rx=".8" />{[7, 19, 33].map((x, i) => (r + i) % 2 ? null : <rect key={x} className="c" x={x + r * 2} y={3 + r * 5} width="2" height="4" />)}</g>),
}

export const Glyph = ({ id }: { id: string }) => <svg className="glyph" viewBox="0 0 48 30" aria-hidden>{G[id]}</svg>
