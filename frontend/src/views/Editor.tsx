import { python } from '@codemirror/lang-python'
import { sql } from '@codemirror/lang-sql'
import { HighlightStyle, syntaxHighlighting } from '@codemirror/language'
import { Prec } from '@codemirror/state'
import { EditorView, keymap } from '@codemirror/view'
import { tags as t } from '@lezer/highlight'
import CodeMirror, { type ReactCodeMirrorRef } from '@uiw/react-codemirror'
import { forwardRef, useMemo, useRef } from 'react'

const look = [
  EditorView.theme({
    '&': { backgroundColor: 'transparent', color: 'var(--ink)', fontSize: '13px', height: '100%' },
    '.cm-content': { fontFamily: 'var(--mono)', padding: '12px 0', caretColor: 'var(--accent)' },
    '.cm-gutters': { backgroundColor: 'transparent', color: 'var(--faint)', border: 'none', fontFamily: 'var(--mono)' },
    '.cm-activeLine, .cm-activeLineGutter': { backgroundColor: 'var(--hover)' },
    '&.cm-focused': { outline: 'none' },
    '.cm-cursor': { borderLeftColor: 'var(--accent)', borderLeftWidth: '2px' },
    '&.cm-focused .cm-selectionBackground, .cm-selectionBackground': { backgroundColor: 'var(--select) !important' },
    '.cm-tooltip': { backgroundColor: 'var(--surface)', border: '1px solid var(--line)', borderRadius: '8px', overflow: 'hidden', boxShadow: 'var(--lift)' },
    '.cm-tooltip-autocomplete ul li': { padding: '4px 10px !important', fontFamily: 'var(--mono)' },
    '.cm-tooltip-autocomplete ul li[aria-selected]': { backgroundColor: 'var(--select)', color: 'var(--ink)' },
    '.cm-placeholder': { color: 'var(--faint)' },
  }),
  syntaxHighlighting(HighlightStyle.define([
    { tag: [t.keyword, t.operatorKeyword, t.modifier], color: 'var(--accent)', fontWeight: '600' },
    { tag: [t.string, t.special(t.string)], color: 'var(--gold-ink)' },
    { tag: [t.number, t.bool, t.null], color: 'var(--red)' },
    { tag: [t.comment], color: 'var(--faint)', fontStyle: 'italic' },
    { tag: [t.function(t.variableName), t.function(t.propertyName), t.typeName, t.standard(t.name)], color: 'var(--teal)' },
  ])),
]

/** Code editor. Ctrl or Cmd with Enter runs it. */
export const Editor = forwardRef<ReactCodeMirrorRef, { value: string; onChange: (v: string) => void; onRun: () => void; lang: 'sql' | 'python'; schema?: Record<string, string[]>; hint?: string; label: string }>(function Editor({ value, onChange, onRun, lang, schema, hint, label }, ref) {
  const run = useRef(onRun)
  run.current = onRun
  const names = JSON.stringify(schema ?? {})
  const extensions = useMemo(() => [
    lang === 'sql' ? sql({ schema: JSON.parse(names), upperCaseKeywords: true }) : python(),
    Prec.highest(keymap.of([{ key: 'Mod-Enter', run: () => (run.current(), true) }])),
    EditorView.lineWrapping,
    EditorView.contentAttributes.of({ 'aria-label': label }),
    ...look,
  ], [lang, names, label])
  return <CodeMirror ref={ref} className="editor" value={value} onChange={onChange} extensions={extensions} theme="none" placeholder={hint} autoFocus={matchMedia('(pointer: fine)').matches} basicSetup={{ foldGutter: false, highlightSelectionMatches: false }} />
})
