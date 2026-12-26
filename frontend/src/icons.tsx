import * as L from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

/** Icons that the server names for its actions. Listed one by one so the bundle holds only these. */
const NAMED: Record<string, LucideIcon> = {
  ArrowDownWideNarrow: L.ArrowDownWideNarrow, ArrowLeftRight: L.ArrowLeftRight, ArrowRightToLine: L.ArrowRightToLine, BetweenHorizontalEnd: L.BetweenHorizontalEnd,
  Binary: L.Binary, Boxes: L.Boxes, Calculator: L.Calculator, CalendarClock: L.CalendarClock, CalendarCog: L.CalendarCog, CalendarDays: L.CalendarDays, CalendarPlus: L.CalendarPlus,
  CalendarRange: L.CalendarRange, CaseSensitive: L.CaseSensitive, ChartBarDecreasing: L.ChartBarDecreasing, ChartLine: L.ChartLine, ChartNoAxesColumnDecreasing: L.ChartNoAxesColumnDecreasing,
  ChartNoAxesCombined: L.ChartNoAxesCombined, ChartScatter: L.ChartScatter, ChartSpline: L.ChartSpline, CircleDot: L.CircleDot, Columns3: L.Columns3, Combine: L.Combine,
  Copy: L.Copy, CopyMinus: L.CopyMinus, CopyPlus: L.CopyPlus, Delete: L.Delete, Dices: L.Dices, Eraser: L.Eraser, Flag: L.Flag, FlipVertical2: L.FlipVertical2,
  GitBranch: L.GitBranch, GitCompareArrows: L.GitCompareArrows, GitMerge: L.GitMerge, Grid2x2: L.Grid2x2, Group: L.Group, Hash: L.Hash, Heading: L.Heading,
  Infinity: L.Infinity, Layers: L.Layers, Link: L.Link, ListChecks: L.ListChecks, ListFilter: L.ListFilter, ListOrdered: L.ListOrdered, ListX: L.ListX, Medal: L.Medal,
  Merge: L.Merge, MoveHorizontal: L.MoveHorizontal, Orbit: L.Orbit, PaintBucket: L.PaintBucket, PanelTop: L.PanelTop, PencilLine: L.PencilLine, Percent: L.Percent,
  Replace: L.Replace, Rows3: L.Rows3, Rows4: L.Rows4, Ruler: L.Ruler, Scale: L.Scale, Scaling: L.Scaling, Scissors: L.Scissors, SeparatorHorizontal: L.SeparatorHorizontal,
  Shapes: L.Shapes, Shuffle: L.Shuffle, Sigma: L.Sigma, SquareFunction: L.SquareFunction, SquareSplitHorizontal: L.SquareSplitHorizontal, Table2: L.Table2,
  TableProperties: L.TableProperties, Target: L.Target, TextCursor: L.TextCursor, TextSelect: L.TextSelect, Trash2: L.Trash2, TrendingUp: L.TrendingUp, Trophy: L.Trophy,
  WandSparkles: L.WandSparkles, Waves: L.Waves,
}

export function Icon({ name, size = 16, className }: { name: string; size?: number; className?: string }) {
  const Shape = NAMED[name] ?? L.Diamond
  return <Shape size={size} strokeWidth={1.75} className={className} aria-hidden />
}

const KINDS: Record<string, LucideIcon> = { number: L.Hash, text: L.Type, date: L.CalendarDays, bool: L.ToggleLeft, duration: L.Timer }
export function KindIcon({ kind, size = 14 }: { kind: string; size?: number }) {
  const Shape = KINDS[kind] ?? L.Type
  return <Shape size={size} strokeWidth={2} className={`kind kind-${kind}`} aria-hidden />
}
