import { ChevronDown, Check, Search as SearchIcon, X } from 'lucide-react'
import { Command } from 'cmdk'
import { rank } from '../format'
import { motion } from 'motion/react'
import { DropdownMenu, Popover, Slider as RSlider, Switch as RSwitch, Tooltip } from 'radix-ui'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

/** Toggle squash. The outer part slides, the inner part deforms, so neither fights the other. */
export function Switch({ checked, onChange, label, help }: { checked: boolean; onChange: (v: boolean) => void; label: string; help?: string }) {
  const id = useId()
  return (
    <div className="switch-row">
      <label htmlFor={id}>{label}{help && <small>{help}</small>}</label>
      <RSwitch.Root id={id} className="switch" checked={checked} onCheckedChange={onChange}>
        <RSwitch.Thumb className="switch-slide"><span key={String(checked)} className="switch-knob" /></RSwitch.Thumb>
      </RSwitch.Root>
    </div>
  )
}

/** Tab pill glide. One highlight is shared by all options and glides between them. */
export function Tabs<T extends string>({ value, options, onChange, label, className = '' }: {
  value: T
  options: { value: T; label: ReactNode; hint?: string }[]
  onChange: (v: T) => void
  label: string
  className?: string
}) {
  const id = useId()
  const move = (e: React.KeyboardEvent, i: number) => {
    const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const next = (i + step + options.length) % options.length
    onChange(options[next].value)
    ;(e.currentTarget.parentElement?.children[next] as HTMLElement)?.focus()
  }
  return (
    <div className={`tabs ${className}`} role="radiogroup" aria-label={label}>
      {options.map((o, i) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value} tabIndex={o.value === value || (!options.some((x) => x.value === value) && !i) ? 0 : -1}
          title={o.hint} className="tab" onClick={() => onChange(o.value)} onKeyDown={(e) => move(e, i)}>
          {o.value === value && <motion.span className="tab-pill" layoutId={`pill-${id}`} transition={{ type: 'spring', stiffness: 520, damping: 34, mass: 0.8 }} />}
          <span className="tab-text">{o.label}</span>
        </button>
      ))}
    </div>
  )
}

/** Search expand. The field is always full size and is uncovered from the button outwards. */
export function SearchExpand({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  const [open, setOpen] = useState(!!value)
  const input = useRef<HTMLInputElement>(null)
  const show = () => {
    setOpen(true)
    requestAnimationFrame(() => input.current?.focus())
  }
  return (
    <div className="expand" data-open={open || !!value}>
      <button type="button" className="icon-btn" aria-label={placeholder} aria-expanded={open} onClick={() => (open && !value ? setOpen(false) : show())}><SearchIcon size={16} /></button>
      <div className="expand-field" inert={!open && !value}>
        <input ref={input} value={value} placeholder={placeholder} aria-label={placeholder} onChange={(e) => onChange(e.target.value)}
          onBlur={() => !value && setOpen(false)}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              onChange('')
              setOpen(false)
            }
          }} />
        {value && <button type="button" className="icon-btn small" aria-label="Clear search" onMouseDown={(e) => e.preventDefault()} onClick={() => onChange('')}><X size={14} /></button>}
      </div>
    </div>
  )
}

/** Origin-aware menu. It grows out of the button that opened it. */
export function Menu({ trigger, children, align = 'start', width }: { trigger: ReactNode; children: ReactNode; align?: 'start' | 'center' | 'end'; width?: number }) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger asChild>{trigger}</DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu" align={align} sideOffset={6} collisionPadding={10} style={{ width }}>{children}</DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}
export function MenuItem({ icon, children, note, onSelect, bad, disabled }: { icon?: ReactNode; children: ReactNode; note?: ReactNode; onSelect: () => void; bad?: boolean; disabled?: boolean }) {
  return (
    <DropdownMenu.Item className={`menu-item ${bad ? 'bad' : ''}`} onSelect={onSelect} disabled={disabled}>
      {icon}<span>{children}</span>{note && <em>{note}</em>}
    </DropdownMenu.Item>
  )
}
export const MenuLabel = ({ children }: { children: ReactNode }) => <DropdownMenu.Label className="menu-label">{children}</DropdownMenu.Label>
export const MenuLine = () => <DropdownMenu.Separator className="menu-line" />

export interface Pick {
  value: string
  label: string
  hint?: string
  icon?: ReactNode
}

/** A select with type-to-find. */
export function Combo({ value, options, onChange, placeholder = 'Choose…', label, optional, free }: {
  value: string
  options: Pick[]
  onChange: (v: string) => void
  placeholder?: string
  label: string
  optional?: boolean
  free?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const now = options.find((o) => o.value === value)
  const choose = (v: string) => {
    onChange(v)
    setOpen(false)
    setText('')
  }
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button type="button" className="select" aria-label={label} data-empty={!now && !value}>
          {now?.icon}<span>{now?.label ?? (value || placeholder)}</span><ChevronDown size={15} className="chevron" aria-hidden />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="menu combo" align="start" sideOffset={5} collisionPadding={10}>
          <Command label={label} loop filter={rank}>
            {(options.length > 7 || free) && <Command.Input className="combo-search" placeholder="Type to find" value={text} onValueChange={setText} />}
            <Command.List>
              <Command.Empty className="combo-none">Nothing matches.</Command.Empty>
              {optional && value && <Command.Item className="menu-item soft" value=" none" onSelect={() => choose('')}><X size={14} /><span>None</span></Command.Item>}
              {free && text && !options.some((o) => o.value === text) && <Command.Item className="menu-item" value={text} onSelect={() => choose(text)}><span>Use “{text}”</span></Command.Item>}
              {options.map((o) => (
                <Command.Item key={o.value} className="menu-item" value={`${o.value} ${o.label}`} onSelect={() => choose(o.value)}>
                  {o.icon}<span>{o.label}</span>{o.hint && <em>{o.hint}</em>}{o.value === value && <Check size={14} />}
                </Command.Item>
              ))}
            </Command.List>
          </Command>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

export function Slider({ value, onChange, min, max, step, label, unit = '' }: { value: number; onChange: (v: number) => void; min: number; max: number; step: number; label: string; unit?: string }) {
  return (
    <div className="slider-row">
      <RSlider.Root className="slider" value={[value]} min={min} max={max} step={step} onValueChange={([v]) => onChange(v)}>
        <RSlider.Track className="slider-track"><RSlider.Range className="slider-range" /></RSlider.Track>
        <RSlider.Thumb className="slider-thumb" aria-label={label} />
      </RSlider.Root>
      <output>{Number(value.toFixed(2))}{unit}</output>
    </div>
  )
}

export function Tip({ text, children, side = 'bottom' }: { text: ReactNode; children: ReactNode; side?: 'top' | 'bottom' | 'left' | 'right' }) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal><Tooltip.Content className="tip" side={side} sideOffset={6} collisionPadding={8}>{text}</Tooltip.Content></Tooltip.Portal>
    </Tooltip.Root>
  )
}

/** A value that settles after typing stops. */
export function useSettled<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}
