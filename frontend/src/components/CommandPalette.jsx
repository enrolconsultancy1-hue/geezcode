import { useEffect, useMemo, useRef, useState } from 'react'
import { useStore } from '../store.jsx'
import { IconSearch, IconFile, IconBuild, IconGear, IconArchitect, IconFlow, IconActivity } from './icons.jsx'

function flatten(nodes, out = []) {
  for (const n of nodes || []) {
    if (n.type === 'file') out.push(n)
    else flatten(n.children, out)
  }
  return out
}

export function CommandPalette() {
  const {
    paletteOpen, setPaletteOpen, tree, jumpToFile, activeSlug,
    setView, startBuild, setSettingsOpen,
  } = useStore()
  const [q, setQ] = useState('')
  const [idx, setIdx] = useState(0)
  const inputRef = useRef(null)
  const listRef = useRef(null)

  useEffect(() => {
    if (paletteOpen) {
      setQ('')
      setIdx(0)
      setTimeout(() => inputRef.current?.focus(), 10)
    }
  }, [paletteOpen])

  const results = useMemo(() => {
    const ql = q.toLowerCase().trim()
    const files = flatten(tree)
    const fileHits = ql
      ? files.filter((f) => f.path.toLowerCase().includes(ql))
      : files.slice(0, 12)

    const actions = [
      ...(activeSlug ? [{
        id: 'run', icon: IconBuild, title: 'Run production pipeline', desc: activeSlug,
        run: () => { startBuild(activeSlug); },
      }] : []),
      { id: 'activity', icon: IconActivity, title: 'Open AI Activity', desc: 'Live agent execution & diffs', run: () => setView('activity') },
      { id: 'architect', icon: IconArchitect, title: 'Open Architect', desc: 'Blueprint & milestones', run: () => setView('architect') },
      { id: 'pipeline', icon: IconFlow, title: 'Open Pipeline', desc: 'Stage status & logs', run: () => setView('pipeline') },
      { id: 'settings', icon: IconGear, title: 'Open Settings', desc: 'AI providers & models', run: () => setSettingsOpen(true) },
    ]
    const actionHits = ql ? actions.filter((a) => a.title.toLowerCase().includes(ql)) : actions

    return { files: fileHits, actions: actionHits }
  }, [q, tree, activeSlug, startBuild, setView, setSettingsOpen])

  useEffect(() => {
    setIdx(0)
  }, [q])

  useEffect(() => {
    listRef.current?.querySelector('[data-sel="true"]')?.scrollIntoView({ block: 'nearest' })
  }, [idx])

  if (!paletteOpen) return null

  const total = results.files.length + results.actions.length
  const items = [
    ...results.files.map((f) => ({ id: 'file:' + f.path, icon: IconFile, title: f.path, desc: 'Open file', file: f })),
    ...results.actions.map((a) => ({ id: 'action:' + a.id, icon: a.icon, title: a.title, desc: a.desc, action: a.run })),
  ]

  const run = async (it) => {
    if (it.file) await jumpToFile(it.file.path)
    if (it.action) it.action()
    setPaletteOpen(false)
  }

  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setIdx((i) => Math.min(i + 1, total - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setIdx((i) => Math.max(i - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); const it = items[idx]; if (it) run(it) }
  }

  return (
    <div className="palette-back" onClick={() => setPaletteOpen(false)}>
      <div className="palette" onClick={(e) => e.stopPropagation()} onKeyDown={onKey}>
        <div className="palette-input">
          <IconSearch width={17} height={17} />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search files and commands…"
            spellCheck={false}
          />
          <kbd>Esc</kbd>
        </div>
        <div className="palette-list" ref={listRef}>
          {items.length === 0 && (
            <div className="palette-empty">No results for “{q}”</div>
          )}
          {items.map((it, i) => (
            <div
              key={it.id}
              data-sel={i === idx}
              className={`palette-item ${i === idx ? 'selected' : ''}`}
              onMouseMove={() => setIdx(i)}
              onClick={() => run(it)}
            >
              <it.icon width={15} height={15} />
              <span className="p-title">{it.title}</span>
              <span className="p-desc">{it.desc}</span>
            </div>
          ))}
        </div>
        <div className="palette-foot">
          <span><kbd>↑</kbd><kbd>↓</kbd> navigate</span>
          <span><kbd>↵</kbd> open</span>
          <span><kbd>Ctrl+K</kbd> toggle</span>
          {activeSlug && <span className="spacer" />}
          <span className="palette-files">{results.files.length} files · {results.actions.length} actions</span>
        </div>
      </div>
    </div>
  )
}