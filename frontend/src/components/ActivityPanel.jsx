import { useEffect, useMemo, useRef, useState } from 'react'
import { useStore } from '../store.jsx'
import { useToast } from './ToastProvider.jsx'
import { IconArchitect, IconBuild, IconFlow, IconTerminal, IconCheck, IconActivity, IconSparkle, IconChevron, IconPlay, IconSpinner, IconCopy, IconFile } from './icons.jsx'
import AiThought from './AiThought.jsx'
import { AskRow, ApprovalCard, DockRow } from './AiDock.jsx'
import { api } from '../api.js'

const STAGE_META = {
  architect: { label: 'Architect Engine', icon: IconArchitect, color: 'var(--accent-2)' },
  builder: { label: 'Builder Engine', icon: IconBuild, color: 'var(--accent)' },
  review: { label: 'Review Engine', icon: IconFlow, color: 'var(--warn)' },
  quality: { label: 'Quality Engine', icon: IconTerminal, color: 'var(--ok)' },
  docs: { label: 'Docs Engine', icon: IconFlow, color: 'var(--accent-2)' },
  package: { label: 'Package Engine', icon: IconBuild, color: 'var(--warn)' },
  deploy: { label: 'Deploy Engine', icon: IconFlow, color: 'var(--accent)' },
  gate: { label: 'Production Gate', icon: IconCheck, color: 'var(--ok)' },
  agent: { label: 'Agent Conversation', icon: IconSparkle, color: 'var(--accent-2)' },
}

function KindIcon({ kind }) {
  switch (kind) {
    case 'ai': return <IconSparkle width={13} height={13} />
    case 'file': return <IconBuild width={13} height={13} />
    case 'cmd': return <IconTerminal width={13} height={13} />
    case 'step': return <IconActivity width={13} height={13} />
    default: return null
  }
}

function DiffView({ diff, open, onToggle, path, mode, added, removed, onOpen, old, onRevert }) {
  const lines = useMemo(() => (diff || '').split('\n'), [diff])
  const { add } = useToast()
  const copyDiff = async (e) => {
    e.stopPropagation()
    try {
      await navigator.clipboard.writeText(diff || '')
      add({ title: 'Diff copied', description: path, status: 'ok' })
    } catch {
      add({ title: 'Copy failed', status: 'danger' })
    }
  }
  return (
    <div className="act-diff">
      <div className="act-diff-head" onClick={onToggle}>
        <IconChevron open={open} width={14} height={14} />
        <span className="act-path" title={path}>{path}</span>
        <span className={`act-mode ${mode === 'create' ? 'create' : 'edit'}`}>{mode === 'create' ? 'created' : 'edited'}</span>
        {added > 0 && <span className="act-cnt add">+{added}</span>}
        {removed > 0 && <span className="act-cnt del">-{removed}</span>}
        <span className="spacer" />
        {onOpen && (
          <button className="act-open" title={`Open ${path} in editor`} onClick={(e) => { e.stopPropagation(); onOpen(path) }}>
            <IconFile width={13} height={13} /> Open
          </button>
        )}
        {onRevert && (
          <button className="act-revert" title="Revert this change" onClick={(e) => { e.stopPropagation(); onRevert() }}>
            Revert
          </button>
        )}
        <button className="act-copy" title="Copy diff" onClick={copyDiff}>
          <IconCopy width={13} height={13} />
        </button>
        <span className="act-toggle">{open ? 'collapse' : 'view diff'}</span>
      </div>
      {open && (
        <div className="act-diff-body">
          {lines.map((l, i) => {
            let cls = 'act-ln'
            let prefix = ' '
            if (l.startsWith('+++') || l.startsWith('---')) { cls += ' hdr'; prefix = ' ' }
            else if (l.startsWith('+')) { cls += ' add'; prefix = '+' }
            else if (l.startsWith('-')) { cls += ' del'; prefix = '-' }
            return (
              <div key={i} className={cls}>
                <span className="act-ln-prefix">{prefix}</span>
                <span>{l.slice(1)}</span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function StageSection({ stage, entries, running, onOpen, onRevert }) {
  const meta = STAGE_META[stage] || { label: stage, icon: IconActivity, color: 'var(--muted)' }
  const [openDiffs, setOpenDiffs] = useState({})
  const [expanded, setExpanded] = useState(true)
  const bodyRef = useRef(null)

  useEffect(() => {
    if (running && bodyRef.current) bodyRef.current.scrollTop = bodyRef.current.scrollHeight
  }, [entries, running])

  const toggleDiff = (id) => setOpenDiffs((p) => ({ ...p, [id]: !p[id] }))

  return (
    <div className={`act-stage ${running ? 'running' : ''}`}>
      <div className="act-stage-head" onClick={() => setExpanded((e) => !e)}>
        <IconChevron open={expanded} width={14} height={14} />
        <span className="act-stage-icon" style={{ color: meta.color }}><meta.icon width={15} height={15} /></span>
        <span className="act-stage-label">{meta.label}</span>
        {running && <IconSpinner width={13} height={13} />}
        <span className="act-stage-count">{entries.length} {entries.length === 1 ? 'event' : 'events'}</span>
        <span className="spacer" />
        <span className="act-stage-toggle">{expanded ? 'collapse' : 'expand'}</span>
      </div>
      {expanded && (
        <div className="act-stage-body" ref={bodyRef}>
          {entries.map((e) => {
            if (e.kind === 'ask' || e.kind === 'approval_request') {
              const Interactive = e.kind === 'ask' ? AskRow : ApprovalCard
              return (
                <div key={e.id} className="act-gate">
                  <Interactive e={{ ...e, detail: e.detail }} />
                </div>
              )
            }
            if (e.kind === 'user' || e.kind === 'reply_ack' || e.kind === 'approval_ack') {
              return <DockRow key={e.id} e={e} />
            }
            if (e.kind === 'file') {
              return (
                <DiffView
                  key={e.id}
                  diff={e.detail?.diff}
                  path={e.detail?.path || e.message}
                  mode={e.detail?.mode}
                  added={e.detail?.added || 0}
                  removed={e.detail?.removed || 0}
                  open={!!openDiffs[e.id]}
                  onToggle={() => toggleDiff(e.id)}
                  onOpen={onOpen}
                  old={e.detail?.old}
                  onRevert={onRevert ? () => onRevert(e.detail?.path || e.message, e.detail?.old, e.detail?.mode) : null}
                />
              )
            }
            if (e.kind === 'cmd') {
              const isExit = e.detail?.exit !== undefined
              return (
                <div key={e.id} className={`act-cmd ${isExit ? 'exit' : 'start'}`}>
                  <IconTerminal width={13} height={13} />
                  <span className={`act-cmd-text ${isExit ? 'exit' : ''}`}>{e.message}</span>
                  {e.tail && (
                    <pre className="act-cmd-out">{e.tail}</pre>
                  )}
                </div>
              )
            }
            if (e.kind === 'token') {
              return (
                <div key={e.id} className="act-token">
                  <IconSparkle width={12} height={12} />
                  <span className="act-token-text">{e.tail || e.message}</span>
                </div>
              )
            }
            if (e.kind === 'ai') {
              return (
                <div key={e.id} className="act-ai-wrap">
                  <div className="act-ai">
                    <IconSparkle width={13} height={13} />
                    <span className="act-ai-msg">{e.message}</span>
                    {e.detail?.model && <code className="act-ai-model">{e.detail.model}</code>}
                  </div>
                  <AiThought text={e.tail} label={e.detail?.model ? `${e.detail.model} output` : 'model output'} />
                </div>
              )
            }
            if (e.kind === 'plan' || e.kind === 'reasoning') {
              return (
                <div key={e.id} className="act-plan">
                  <IconSparkle width={13} height={13} />
                  <div className="act-plan-body">
                    <div className="act-plan-msg">{e.message}</div>
                    {e.detail?.tasks?.length > 0 && (
                      <ul className="act-plan-tasks">
                        {e.detail.tasks.slice(0, 8).map((t, i) => <li key={i}>{t}</li>)}
                      </ul>
                    )}
                  </div>
                </div>
              )
            }
            return (
              <div key={e.id} className="act-step">
                <span className="act-step-dot" style={{ background: meta.color }} />
                <KindIcon kind={e.kind} />
                <span className="act-step-msg">{e.message}</span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function ActivityPanel() {
  const { activityLog, pipeline, pipelineRunning, activeSlug, startBuild, jumpToFile, refreshTree } = useStore()
  const { add } = useToast()
  const [filter, setFilter] = useState('all')
  const [live, setLive] = useState(true)
  const scrollRef = useRef(null)

  const revertFile = async (path, old, mode) => {
    try {
      if (mode === 'create') await api.deleteEntry(activeSlug, path)
      else await api.writeFile(activeSlug, path, old || '')
      refreshTree()
      add({ title: 'Reverted', description: path, status: 'ok' })
    } catch (err) {
      add({ title: 'Revert failed', description: String(err?.message || err), status: 'danger' })
    }
  }

  const groups = useMemo(() => {
    const list = filter === 'all' ? activityLog : activityLog.filter((e) => e.stage === filter)
    const byStage = {}
    for (const e of list) {
      ;(byStage[e.stage] = byStage[e.stage] || []).push(e)
    }
    return byStage
  }, [activityLog, filter])

  const stats = useMemo(() => {
    const s = { files: 0, added: 0, removed: 0, cmds: 0, steps: 0 }
    for (const e of activityLog) {
      if (e.kind === 'file') { s.files++; s.added += e.detail?.added || 0; s.removed += e.detail?.removed || 0 }
      else if (e.kind === 'cmd') s.cmds++
      else if (e.kind === 'step') s.steps++
    }
    return s
  }, [activityLog])

  useEffect(() => {
    if (live && scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [activityLog, live])

  const stages = Object.keys(groups).length > 0 ? Object.keys(groups) : Object.keys(STAGE_META)

  return (
    <div className="wrap-scroll">
      <div className="activity">
        <div className="section-head act-toolbar">
          <h2>AI Execution Activity</h2>
          <span className="chip"><span className={`status-dot ${pipelineRunning ? 'building' : ''}`} />
            {pipelineRunning ? 'agent working' : pipeline?.gate?.status === 'passed' ? 'build complete' : 'idle'}
          </span>
          <span className="spacer" />
          <div className="act-filters">
            <button className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')}>All</button>
            {Object.keys(STAGE_META).map((s) => (
              <button key={s} className={filter === s ? 'active' : ''} onClick={() => setFilter(s)}>{s}</button>
            ))}
          </div>
          <button className={`iconbtn ${live ? 'act-live-on' : ''}`} title="Auto-scroll" onClick={() => setLive((l) => !l)}>
            <IconActivity width={16} height={16} />
          </button>
          {activeSlug && (
            <button className="btn btn-sm btn-primary" onClick={() => startBuild(activeSlug)} disabled={pipelineRunning}>
              <IconPlay width={13} height={13} /> {pipelineRunning ? 'Running…' : 'Run pipeline'}
            </button>
          )}
        </div>

        {activityLog.length > 0 && (
          <div className="act-stats">
            <span><b>{stats.files}</b> files</span>
            <span className="add">+{stats.added}</span>
            <span className="del">-{stats.removed}</span>
            <span className="sep" />
            <span><b>{stats.steps}</b> steps</span>
            <span><b>{stats.cmds}</b> commands</span>
          </div>
        )}

        {activityLog.length === 0 && (
          <div className="act-empty">
            <IconSparkle width={40} height={40} />
            <h3>No AI activity yet</h3>
            <p>The agent's live actions — model calls, file writes, command output — will stream here as the pipeline runs.</p>
            {activeSlug && (
              <button className="btn btn-primary" onClick={() => startBuild(activeSlug)} disabled={pipelineRunning}>
                <IconPlay width={14} height={14} /> Run the production pipeline
              </button>
            )}
          </div>
        )}

        <div className="act-scroll" ref={scrollRef}>
          {stages.map((s) => (
            <StageSection
              key={s}
              stage={s}
              entries={groups[s] || []}
              running={pipelineRunning && pipeline[s]?.status === 'running'}
              onOpen={jumpToFile}
              onRevert={revertFile}
            />
          ))}
        </div>
      </div>
    </div>
  )
}