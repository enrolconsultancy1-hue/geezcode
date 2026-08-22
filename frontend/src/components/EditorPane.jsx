import { memo, useRef, useState } from 'react'
import Editor from '@monaco-editor/react'
import { useStore } from '../store.jsx'
import { useToast } from './ToastProvider.jsx'
import { IconX, IconPlay, IconTerminal, IconFile, IconSearch, IconSparkle, IconActivity, IconCheck, IconSpinner } from './icons.jsx'
import AiDock from './AiDock.jsx'
import TerminalPanel from './TerminalPanel.jsx'

function languageOf(name) {
  const ext = name.split('.').pop().toLowerCase()
  const map = {
    js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript', py: 'python',
    pyc: 'python', json: 'json', md: 'markdown', yml: 'yaml', yaml: 'yaml', sql: 'sql',
    sh: 'shell', bash: 'shell', html: 'html', css: 'css', scss: 'scss', toml: 'ini', env: 'ini', txt: 'plaintext',
  }
  return map[ext] || 'plaintext'
}

function TabBar() {
  const { tabs, activeFile, openFile, closeTab, saveFile, activeSlug, aiPanelOpen, setAiPanelOpen, setPaletteOpen, terminalOpen, setTerminalOpen } = useStore()
  const tabSave = async (t) => { if (t.dirty) await saveFile(t.path, t.content) }
  return (
    <div className="tabbar">
      <div className="tabbar-tabs">
        {tabs.map((t) => (
          <div key={t.path} className={`tab ${activeFile === t.path ? 'active' : ''}`}
            onClick={() => activeFile !== t.path && openFile(t.path)} title={t.path}>
            <IconFile width={13} height={13} style={{ color: t.dirty ? 'var(--warn)' : 'var(--muted)', flexShrink: 0 }} />
            <span className="nm">{t.name}</span>
            {t.dirty && <span style={{ color: 'var(--warn)', fontSize: 11 }}>●</span>}
            <span className="close" onClick={(e) => { e.stopPropagation(); tabSave(t).then(() => closeTab(t.path)) }}>
              <IconX width={12} height={12} />
            </span>
          </div>
        ))}
        {tabs.length === 0 && <div style={{ padding: '8px 14px', color: 'var(--muted-2)', fontSize: 12.5 }}>Open a file from the explorer</div>}
      </div>
      <div className="tabbar-right">
        <button className={`iconbtn ${terminalOpen ? 'active' : ''}`} title="Toggle Terminal (Ctrl+`)" onClick={() => setTerminalOpen((o) => !o)}>
          <IconTerminal width={15} height={15} />
        </button>
        <button className={`iconbtn ${aiPanelOpen ? 'active' : ''}`} title="Toggle AI Agent panel (Ctrl+J)" onClick={() => setAiPanelOpen((o) => !o)}>
          <IconSparkle width={15} height={15} />
        </button>
        <button className="iconbtn" title="Command palette (Ctrl+K)" onClick={() => setPaletteOpen(true)}>
          <IconSearch width={15} height={15} />
        </button>
      </div>
    </div>
  )
}

const STAGE_LABELS = {
  architect: 'Architect Engine', builder: 'Builder Engine', review: 'Review Engine',
  quality: 'Quality Engine', docs: 'Docs Engine', package: 'Package Engine',
  deploy: 'Deploy Engine', gate: 'Production Gate',
}

function AgentStatusBar() {
  const { pipeline, pipelineRunning, activityLog, setAiPanelOpen, setView } = useStore()
  const done = pipeline?.gate?.status === 'passed'
  if (!pipelineRunning && !done) return null
  const runningStage = Object.entries(pipeline).find(([, v]) => v?.status === 'running')?.[0] || null
  const stageName = STAGE_LABELS[runningStage] || (runningStage || 'Agent')
  const latest = [...activityLog].reverse().find((e) => e.message)?.message || ''
  return (
    <div className={`agent-bar ${done ? 'done' : ''}`}>
      {done ? <IconCheck width={14} height={14} /> : <IconSpinner width={14} height={14} />}
      <span className="agent-bar-msg">
        {done ? (
          <b>Build complete - project ready to ship.</b>
        ) : (
          <><b>{stageName}</b>{latest ? ` - ${latest}` : ''}</>
        )}
      </span>
      <span className="spacer" />
      {done ? (
        <button className="agent-bar-btn" onClick={() => setView('activity')}>Review activity</button>
      ) : (
        <button className="agent-bar-btn" onClick={() => setAiPanelOpen(true)}>Show agent</button>
      )}
    </div>
  )
}

const EditorPane = memo(function EditorPane() {
  const { tabs, setTabs, activeFile, saveFile, activeSlug, openFile, setCmdHistory, aiPanelOpen, terminalOpen } = useStore()
  const { add } = useToast()
  const active = tabs.find((t) => t.path === activeFile) || tabs[0] || null
  const editorRef = useRef(null)

  const onChange = (value) => {
    if (!active) return
    setTabs((prev) => prev.map((t) => (t.path === active.path ? { ...t, content: value ?? '', dirty: true } : t)))
  }

  const doSave = async () => {
    if (!active) return
    await saveFile(active.path, active.content)
    add({ title: 'File saved', description: active.path, status: 'ok' })
  }

  const run = async (cmd) => {
    if (!activeSlug) return
    const res = await fetch(`/api/projects/${activeSlug}/run`, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ command: cmd }),
    })
    const json = await res.json()
    setCmdHistory((prev) => [...prev, { cmd, output: (json.stdout || '') + (json.stderr || ''), ok: json.ok }])
  }

  const quickRun = async () => {
    const file = active?.name || ''
    const lower = file.toLowerCase()
    if (lower.endsWith('.py')) await run(`python ${file}`)
    else if (lower.endsWith('.js') || lower.endsWith('.mjs') || lower.endsWith('.cjs')) await run(`node ${file}`)
    else if (lower.endsWith('.ts')) await run(`npx tsx ${file}`)
    else await run('npm run dev')
  }

  return (
    <div className="editor-wrap" style={{ display: 'flex', flexDirection: 'column', minWidth: 0, height: '100%' }}>
      <TabBar />
      <AgentStatusBar />
      <div style={{ flex: 1, minHeight: 0, display: 'flex' }}>
        <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
          <div style={{ flex: 1, minHeight: 0, position: 'relative' }}>
            {active ? (
              <>
                <Editor
                  key={active.path}
                  path={active.path}
                  defaultLanguage={languageOf(active.name)}
                  value={active.content}
                  theme="vs-dark"
                  onChange={onChange}
                  onMount={(editor) => { editorRef.current = editor }}
                  options={{
                    fontSize: 13.5, fontFamily: "'Cascadia Code', 'JetBrains Mono', Consolas, monospace",
                    minimap: { enabled: false }, scrollBeyondLastLine: false, automaticLayout: true,
                    tabSize: 2, wordWrap: 'off', padding: { top: 12 },
                    scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
                    renderWhitespace: 'selection', smoothScrolling: true, cursorBlinking: 'smooth',
                  }}
                />
                <div style={{ position: 'absolute', right: 12, bottom: 12, display: 'flex', flexDirection: 'column', gap: 6, zIndex: 5 }}>
                  <button className="btn btn-sm btn-mint" style={{ boxShadow: '0 6px 18px -6px rgba(0,0,0,.6)' }} onClick={quickRun} title="Run this file">
                    <IconPlay width={13} height={13} /> Run
                  </button>
                  <button className="btn btn-sm btn-ghost" style={{ boxShadow: '0 6px 18px -6px rgba(0,0,0,.6)' }} onClick={doSave} title="Save (Ctrl+S)">
                    Save
                  </button>
                </div>
              </>
            ) : (
              <div className="editor-empty">
                <div style={{ textAlign: 'center', display: 'flex', flexDirection: 'column', gap: 10, alignItems: 'center' }}>
                  <IconFile width={40} height={40} style={{ color: 'var(--muted-2)' }} />
                  Select a file from the explorer to start editing
                </div>
              </div>
            )}
          </div>
          {terminalOpen && <TerminalPanel />}
        </div>
        {aiPanelOpen && <AiDock />}
      </div>
    </div>
  )
})

export default EditorPane