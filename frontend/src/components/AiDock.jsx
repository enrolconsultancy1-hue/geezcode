import { useEffect, useRef, useState } from 'react'
import Editor, { DiffEditor } from '@monaco-editor/react'
import { useStore } from '../store.jsx'
import { useToast } from './ToastProvider.jsx'
import {
  IconSparkle, IconSparkle2, IconBuild, IconTerminal, IconActivity, IconPlay,
  IconX, IconSearch, IconModels, IconFile,
} from './icons.jsx'
import AiThought from './AiThought.jsx'
import { api } from '../api.js'

function languageOf(name) {
  const ext = (name || '').split('.').pop().toLowerCase()
  const map = {
    js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript', py: 'python',
    json: 'json', md: 'markdown', yml: 'yaml', yaml: 'yaml', sql: 'sql',
    sh: 'shell', bash: 'shell', html: 'html', css: 'css', scss: 'scss', toml: 'ini', env: 'ini',
  }
  return map[ext] || 'plaintext'
}

const STAGE_COLOR = {
  architect: 'var(--accent-2)', builder: 'var(--accent)', review: 'var(--warn)',
  quality: 'var(--ok)', docs: 'var(--accent-2)', package: 'var(--warn)',
  deploy: 'var(--accent)', gate: 'var(--ok)',
}

function DockRow({ e }) {
  const { jumpToFile, activeSlug, refreshTree } = useStore()
  const { add } = useToast()
  switch (e.kind) {
    case 'file': {
      const path = e.detail?.path || e.message
      const mode = e.detail?.mode || 'create'
      const old = e.detail?.old
      const revert = async () => {
        try {
          if (mode === 'create') await api.deleteEntry(activeSlug, path)
          else await api.writeFile(activeSlug, path, old || '')
          refreshTree()
          add({ title: 'Reverted', description: path, status: 'ok' })
        } catch (err) {
          add({ title: 'Revert failed', description: String(err?.message || err), status: 'danger' })
        }
      }
      return (
        <div className="dock-file">
          <IconBuild width={13} height={13} />
          <span className="dock-file-path" title={path}>{path}</span>
          <span className={`dock-mode ${mode === 'create' ? 'create' : 'edit'}`}>{mode === 'create' ? 'new' : 'edit'}</span>
          <button className="dock-open" title={`Open ${path} in editor`} onClick={() => jumpToFile(path)}>
            <IconFile width={13} height={13} /> Open
          </button>
          <button className="dock-revert" title="Revert this change" onClick={revert}>Revert</button>
        </div>
      )
    }
    case 'cmd':
      return (
        <div className="dock-cmd">
          <IconTerminal width={13} height={13} />
          <code>{e.message}</code>
        </div>
      )
    case 'cmd_out':
      return <div className="dock-out"><code>{e.message}</code></div>
    case 'ai':
      return (
        <div className="dock-ai-wrap">
          <div className="dock-ai">
            <IconSparkle width={13} height={13} />
            <span>{e.message}</span>
            {e.detail?.model && <code className="dock-model-chip">{e.detail.model}</code>}
          </div>
          <AiThought text={e.tail} label="model output" compact />
        </div>
      )
    case 'token':
      return <div className="dock-token"><code>{e.tail || e.message}</code></div>
    case 'step':
      return (
        <div className="dock-step">
          <IconActivity width={13} height={13} />
          <span>{e.message}</span>
        </div>
      )
    case 'plan':
    case 'reasoning':
      return (
        <div className="dock-plan">
          <IconSparkle width={13} height={13} />
          <span>{e.message}</span>
        </div>
      )
    case 'user':
      return (
        <div className="dock-user-msg">
          <span className="dock-user-label">you</span>
          <span>{e.message}</span>
        </div>
      )
    case 'reply_ack':
      return (
        <div className="dock-step dock-ack">
          <IconActivity width={13} height={13} />
          <span>{e.message}</span>
        </div>
      )
    case 'ask':
      return <AskRow e={e} />
    case 'approval_request':
      return <ApprovalCard e={e} />
    case 'approval_ack':
      return (
        <div className="dock-step dock-ack">
          <IconActivity width={13} height={13} />
          <span>{e.message}</span>
        </div>
      )
    default:
      return <div className="dock-step"><span>{e.message}</span></div>
  }
}

function ApprovalCard({ e }) {
  const { sendApproval } = useStore()
  const [decided, setDecided] = useState(false)
  const [viewing, setViewing] = useState(null)
  const files = e.detail?.files || []
  const [excluded, setExcluded] = useState(() => new Set())
  const toggle = (path) => {
    setExcluded((prev) => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }
  const send = (approved, autoApproveRest = false) => {
    sendApproval({ approved, rejected: [...excluded], auto_approve_rest: autoApproveRest })
    setDecided(true)
  }
  if (!files.length) return null
  return (
    <div className={`dock-approval ${decided ? 'decided' : ''}`}>
      <div className="dock-approval-head">
        <IconBuild width={13} height={13} />
        <span>{e.message}</span>
      </div>
      <div className="dock-approval-files">
        {files.map((f) => (
          <div key={f.path} className={`dock-approval-file ${excluded.has(f.path) ? 'excluded' : ''}`}>
            <input type="checkbox" checked={!excluded.has(f.path)} onChange={() => toggle(f.path)} disabled={decided} />
            <span className={`dock-mode ${f.mode === 'create' ? 'create' : 'edit'}`}>{f.mode === 'create' ? 'new' : 'edit'}</span>
            <code className="dock-approval-path" title={f.path}>{f.path}</code>
            <span className="dock-diffstat">
              {typeof f.added === 'number' && <em className="add">+{f.added}</em>}
              {typeof f.removed === 'number' && f.removed > 0 && <em className="del">−{f.removed}</em>}
            </span>
            {!decided && (
              <button className="dock-diffbtn" title="Review full diff" onClick={() => setViewing(f)}>diff</button>
            )}
          </div>
        ))}
      </div>
      {!decided ? (
        <div className="dock-approval-actions">
          <button className="btn btn-sm btn-primary" onClick={() => send(true)}>Approve & write</button>
          <button className="btn btn-sm btn-mint" title="Approve this and all remaining proposals in this build" onClick={() => send(true, true)}>Approve rest</button>
          <button className="btn btn-sm btn-ghost" onClick={() => send(false)}>Skip</button>
          <span className="dock-ask-hint">untick files to exclude</span>
        </div>
      ) : (
        <div className="dock-approval-actions"><span className="dock-ask-hint">decision sent — agent continuing…</span></div>
      )}
      {viewing && (
        <DiffModal
          file={viewing}
          onClose={() => setViewing(null)}
          onUseEdited={(content) => {
            sendApproval({ approved: true, rejected: [...excluded], edits: { [viewing.path]: content } })
            setDecided(true)
            setViewing(null)
          }}
        />
      )}
    </div>
  )
}

function DiffModal({ file, onClose, onUseEdited }) {
  const editorRef = useRef(null)
  return (
    <div className="diff-overlay" onClick={onClose}>
      <div className="diff-modal" onClick={(ev) => ev.stopPropagation()}>
        <div className="diff-head">
          <IconBuild width={14} height={14} />
          <code>{file.path}</code>
          <span className={`dock-mode ${file.mode === 'create' ? 'create' : 'edit'}`}>{file.mode === 'create' ? 'new' : 'edit'}</span>
          <span className="spacer" />
          {onUseEdited && <button className="btn btn-sm btn-mint" title="Edit the right side, then apply your version" onClick={() => onUseEdited(editorRef.current?.getModifiedEditor?.().getValue() ?? (file.new || ''))}>Use edited version</button>}
          <button className="iconbtn" onClick={onClose} title="Close"><IconX width={15} height={15} /></button>
        </div>
        <div className="diff-body">
          <DiffEditor
            original={file.old || ''}
            modified={file.new || ''}
            language={languageOf(file.path)}
            theme="vs-dark"
            onMount={(editor) => { editorRef.current = editor }}
            options={{
              readOnly: false, renderSideBySide: true, fontSize: 12.5,
              minimap: { enabled: false }, scrollBeyondLastLine: false, automaticLayout: true,
              originalEditable: false,
            }}
          />
        </div>
      </div>
    </div>
  )
}

export { AskRow, ApprovalCard, DockRow }

function AskRow({ e }) {
  const { sendAgentMessage } = useStore()
  const [answered, setAnswered] = useState(false)
  const reply = (text) => {
    sendAgentMessage(text)
    setAnswered(true)
  }
  return (
    <div className={`dock-ask ${answered ? 'answered' : ''}`}>
      <div className="dock-ask-q">
        <IconSparkle width={13} height={13} />
        <span>{e.detail?.question || e.message}</span>
      </div>
      {!answered && (
        <div className="dock-ask-actions">
          <button className="btn btn-sm btn-primary" onClick={() => reply('proceed')}>Proceed</button>
          <span className="dock-ask-hint">…or type below to steer</span>
        </div>
      )}
    </div>
  )
}

export default function AiDock() {
  const { activityLog, pipelineRunning, pipeline, activeSlug, startBuild, settings, aiPanelOpen, setAiPanelOpen, setPaletteOpen, sendAgentMessage, refreshSettings } = useStore()
  const { add } = useToast()
  const scrollRef = useRef(null)
  const [chat, setChat] = useState('')

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [activityLog])

  const run = () => {
    startBuild(activeSlug)
    add({ title: 'Pipeline started', description: `Building ${activeSlug}`, status: 'ok' })
  }

  const autopilot = Boolean(settings?.autopilot)
  const toggleAutopilot = async () => {
    try {
      await api.saveSettings({ profiles: settings?.profiles || [], active_profile: settings?.active_profile, autopilot: !autopilot })
      await refreshSettings()
      add({
        title: !autopilot ? 'Autopilot ON' : 'Autopilot OFF',
        description: !autopilot ? 'The agent will build without approval gates.' : 'The agent will pause for your approval again.',
        status: 'ok',
      })
    } catch (err) {
      add({ title: 'Could not update Autopilot', description: String(err?.message || err), status: 'danger' })
    }
  }

  const sendChat = (e) => {
    e.preventDefault()
    if (!chat.trim()) return
    if (!sendAgentMessage(chat)) {
      add({ title: 'Not connected', description: 'Open a project to talk to the agent.', status: 'danger' })
      return
    }
    setChat('')
  }

  const activeProfile = (settings?.profiles || []).find((p) => p.id === settings?.active_profile)
  const model = activeProfile?.builder_model || activeProfile?.model || 'offline engine'
  const gatePassed = pipeline?.gate?.status === 'passed'
  const stage = Object.entries(pipeline).find(([, v]) => v?.status === 'running')?.[0] || null

  const status = pipelineRunning ? (stage || 'building') : gatePassed ? 'complete' : 'idle'
  const statusLabel = pipelineRunning ? `${stage || 'agent'} working…` : gatePassed ? 'build complete' : 'idle'

  return (
    <aside className={`aidock ${aiPanelOpen ? 'open' : ''}`}>
      <div className="dock-head">
        <div className="dock-title">
          <IconSparkle2 width={15} height={15} />
          <span>AI Agent</span>
          <span className={`dock-status ${status}`}><span className="status-dot" />{statusLabel}</span>
        </div>
        <button className="iconbtn" title="Command palette (Ctrl+K)" onClick={() => setPaletteOpen(true)}>
          <IconSearch width={15} height={15} />
        </button>
        <button className="iconbtn" title="Collapse AI panel (Ctrl+J)" onClick={() => setAiPanelOpen(false)}>
          <IconX width={15} height={15} />
        </button>
      </div>
      <div className="dock-model">
        <IconModels width={14} height={14} />
        <code title={model}>{model}</code>
        <span className="spacer" />
        <button
          className={`dock-autopilot ${autopilot ? 'on' : ''}`}
          onClick={toggleAutopilot}
          title="Autopilot: build without pausing at approval gates (chat steering still works)"
        >
          ⚡ Autopilot {autopilot ? 'ON' : 'OFF'}
        </button>
      </div>
      <div className="dock-body" ref={scrollRef}>
        {activityLog.length === 0 ? (
          <div className="dock-empty">
            <IconSparkle width={30} height={30} />
            <p>The agent's live actions will stream here.</p>
            {activeSlug && (
              <button className="btn btn-sm btn-primary" onClick={run} disabled={pipelineRunning}>
                <IconPlay width={12} height={12} /> Run pipeline
              </button>
            )}
          </div>
        ) : (
          activityLog.slice(-300).map((e) => <DockRow key={e.id} e={e} />)
        )}
      </div>
      {activeSlug && (
        <div className="dock-foot">
          <form className="dock-chat" onSubmit={sendChat}>
            <input
              value={chat}
              onChange={(e) => setChat(e.target.value)}
              placeholder={pipelineRunning ? 'Steer the agent… (e.g. "use SQLite instead")' : 'Leave notes for the next build…'}
            />
            <button type="submit" className="btn btn-sm btn-primary" disabled={!chat.trim()}>Send</button>
          </form>
          <button className="btn btn-sm btn-primary" onClick={run} disabled={pipelineRunning}>
            {pipelineRunning ? <span className="spin">◌</span> : <IconPlay width={12} height={12} />}
            {pipelineRunning ? 'Agent working…' : 'Run pipeline'}
          </button>
        </div>
      )}
    </aside>
  )
}