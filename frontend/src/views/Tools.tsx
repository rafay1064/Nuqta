import { motion } from 'motion/react'
import { useMemo, useState } from 'react'
import { Icon } from '../icons'
import { openOp, useApp } from '../store'
import { SearchExpand, Tabs } from '../ui/controls'

/** Every operation as a button, grouped the way people look for them. */
export function Tools() {
  const ops = useApp((s) => s.boot!.ops)
  const open = useApp((s) => s.op?.id)
  const column = useApp((s) => s.column)
  const [area, setArea] = useState<'clean' | 'shape'>('clean')
  const [find, setFind] = useState('')
  const groups = useMemo(() => {
    const q = find.trim().toLowerCase()
    const out = new Map<string, typeof ops>()
    for (const o of ops) if (q ? `${o.title} ${o.blurb} ${o.keywords} ${o.group}`.toLowerCase().includes(q) : o.area === area) out.set(o.group, [...(out.get(o.group) ?? []), o])
    return [...out]
  }, [ops, area, find])
  return (
    <aside className="tools" aria-label="Actions">
      <div className="tools-top">
        {!find && <Tabs label="Kind of action" value={area} onChange={setArea} options={[{ value: 'clean', label: 'Clean' }, { value: 'shape', label: 'Transform' }]} />}
        <SearchExpand value={find} onChange={setFind} placeholder="Find an action" />
      </div>
      <motion.div key={area + !!find} className="tools-list" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
        {groups.map(([g, list]) => (
          <section key={g}>
            <h3>{g}</h3>
            {list.map((o) => <button key={o.id} type="button" className="tool" title={o.blurb} aria-current={open === o.id || undefined} onClick={() => openOp(o.id, column ? { _column: column } : {})}><Icon name={o.icon} />{o.title}</button>)}
          </section>
        ))}
        {!groups.length && <p className="field-none">No action matches “{find}”.</p>}
      </motion.div>
    </aside>
  )
}
