import { Command } from 'cmdk'
import { ChartColumn, FolderOpen, Moon, Redo2, Search, Settings2, Table2, Undo2 } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { rank } from '../format'
import { Icon } from '../icons'
import { focus, openChart, openOp, openStudy, redo, set, undo, useApp } from '../store'
import { flipTheme } from '../theme'

/** Ctrl K: everything the app can do, by typing. */
export function Palette() {
  const open = useApp((s) => s.dialog === 'palette')
  const boot = useApp((s) => s.boot)!
  const tables = useApp((s) => s.tables)
  const active = useApp((s) => s.active)
  const column = useApp((s) => s.column)
  const close = () => set({ dialog: 'none' })
  const go = (f: () => void) => () => {
    close()
    f()
  }
  return (
    <Dialog.Root open={open} onOpenChange={(o) => set({ dialog: o ? 'palette' : 'none' })}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="palette-box" aria-describedby={undefined}>
          <Dialog.Title className="sr">Find an action</Dialog.Title>
          <Command label="Find an action" loop filter={rank}>
            <div className="palette-find"><Search size={17} aria-hidden /><Command.Input autoFocus placeholder={active ? 'Fill gaps, sort, join, forecast…' : 'Type to find'} /></div>
            <Command.List>
              <Command.Empty className="combo-none">Nothing matches. Try a simpler word, such as “duplicate”.</Command.Empty>
              {active && (
                <>
                  <Command.Group heading="Clean and transform">{boot.ops.map((o) => <Command.Item key={o.id} className="menu-item" value={`${o.title} ${o.id}`} keywords={[o.keywords, o.blurb, o.group]} onSelect={go(() => openOp(o.id, column ? { _column: column } : {}))}><Icon name={o.icon} /><span>{o.title}</span><em>{o.group}</em></Command.Item>)}</Command.Group>
                  <Command.Group heading="Questions">{boot.studies.map((o) => <Command.Item key={o.id} className="menu-item" value={`${o.title} study ${o.id}`} keywords={[o.keywords, o.blurb]} onSelect={go(() => openStudy(o.id))}><Icon name={o.icon} /><span>{o.title}</span><em>Analysis</em></Command.Item>)}</Command.Group>
                  <Command.Group heading="Charts">{boot.charts.map((o) => <Command.Item key={o.id} className="menu-item" value={`${o.title} chart ${o.id}`} keywords={[o.blurb, 'graph plot diagram']} onSelect={go(() => openChart(o.id, {}))}><ChartColumn size={16} /><span>{o.title}</span><em>Chart</em></Command.Item>)}</Command.Group>
                </>
              )}
              <Command.Group heading="App">
                <Command.Item className="menu-item" value="open file import data" onSelect={() => set({ dialog: 'open', openTab: 'file' })}><FolderOpen size={16} /><span>Open data</span></Command.Item>
                {active && <Command.Item className="menu-item" value="read file again header separator encoding decimal sheet" onSelect={() => set({ dialog: 'source' })}><Settings2 size={16} /><span>Change how the file is read</span></Command.Item>}
                {active && <Command.Item className="menu-item" value="undo back" onSelect={go(undo)}><Undo2 size={16} /><span>Undo</span></Command.Item>}
                {active && <Command.Item className="menu-item" value="redo forward" onSelect={go(redo)}><Redo2 size={16} /><span>Redo</span></Command.Item>}
                <Command.Item className="menu-item" value="dark light theme" onSelect={go(() => flipTheme())}><Moon size={16} /><span>Switch between light and dark</span></Command.Item>
                {tables.map((t) => <Command.Item key={t.id} className="menu-item" value={`table ${t.name} ${t.id}`} onSelect={go(() => void focus(t.id))}><Table2 size={16} /><span>Go to {t.name}</span></Command.Item>)}
              </Command.Group>
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
