import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api.js'
import { applyPipelineEvent, isPipelineOver, appendActivityLog } from './pipelineState.js'

const Ctx = createContext(null)

const EMPTY_IDEA = {
  projectName: '',
  oneLiner: '',
  problem: '',
  targetUsers: '',
  coreFeatures: [],
  businessModel: 'SaaS subscription',
  monetization: 'Freemium',
  integrations: [],
  constraints: [],
  compliance: [],
  platform: 'Web App',
  techPreferences: '',
  teamSkill: 'Beginner',
  timeline: '1-3 months',
  successCriteria: '',
}

export function StoreProvider({ children }) {
  const [health, setHealth] = useState(null)
  const [settings, setSettings] = useState(null)
  const [projects, setProjects] = useState([])
  const [activeSlug, setActiveSlug] = useState(null)
  const [project, setProject] = useState(null)
  const [tree, setTree] = useState([])
  const [view, setView] = useState('welcome')
  const [tabs, setTabs] = useState([])
  const [activeFile, setActiveFile] = useState(null)
  const [pipeline, setPipeline] = useState({})
  const [pipelineEvents, setPipelineEvents] = useState([])
  const [activityLog, setActivityLog] = useState([])
  const [pipelineRunning, setPipelineRunning] = useState(false)
  const [cmdHistory, setCmdHistory] = useState([])
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [newProjectOpen, setNewProjectOpen] = useState(false)
  const [isLoggedIn, setIsLoggedIn] = useState(true)
  const [user, setUser] = useState({ id: 'default-test-user', email: 'developer@geezcode.local', display_name: 'Test Developer' })
  const [aiPanelOpen, setAiPanelOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [terminalOpen, setTerminalOpen] = useState(false)

  const wsPipes = useRef({})
  const wsTerms = useRef({})
  const treeRefresh = useRef(null)
  const pipelineRunningRef = useRef(false)
  const activeSlugRef = useRef(null)
  useEffect(() => { activeSlugRef.current = activeSlug }, [activeSlug])

  useEffect(() => { pipelineRunningRef.current = pipelineRunning }, [pipelineRunning])

  const refreshHealth = useCallback(async () => {
    try {
      const h = await api.health()
      setHealth(h)
    } catch { setHealth(null) }
  }, [])

  const refreshAuth = useCallback(async () => {
    try {
      const m = await api.me()
      setUser(m.user || { id: 'default-test-user', email: 'developer@geezcode.local', display_name: 'Test Developer' })
      setIsLoggedIn(true)
    } catch {
      setUser({ id: 'default-test-user', email: 'developer@geezcode.local', display_name: 'Test Developer' })
      setIsLoggedIn(true)
    }
  }, [])

  const refreshSettings = useCallback(async () => {
    try {
      const s = await api.getSettings()
      setSettings(s)
    } catch { setSettings(null) }
  }, [])

  const refreshProjects = useCallback(async () => {
    try {
      const p = await api.listProjects()
      setProjects(p.projects || [])
    } catch { setProjects([]) }
  }, [])

  const loadProject = useCallback(async (slug) => {
    const p = await api.getProject(slug)
    setProject(p.project)
    setTree(p.project.tree || [])
    setPipeline(p.project.pipeline || {})
    setActiveFile(null)
  }, [])

  const openTabs = useCallback((files) => {
    setTabs((prev) => {
      const next = [...prev]
      for (const f of files) {
        if (!next.some((t) => t.path === f.path)) next.push(f)
      }
      return next
    })
  }, [])

  const openFile = useCallback(async (path) => {
    if (!activeSlug) return
    const res = await api.readFile(activeSlug, path)
    openTabs([{ path, name: path.split('/').pop(), content: res.content, dirty: false }])
    setActiveFile(path)
  }, [activeSlug, openTabs])

  const saveFile = useCallback(async (path, content) => {
    if (!activeSlug) return
    await api.writeFile(activeSlug, path, content)
    setTabs((prev) => prev.map((t) => (t.path === path ? { ...t, content, dirty: false } : t)))
  }, [activeSlug])

  const closeTab = useCallback((path) => {
    setTabs((prev) => prev.filter((t) => t.path !== path))
    setActiveFile((cur) => (cur === path ? null : cur))
  }, [])

  const refreshTree = useCallback(async () => {
    if (!activeSlug) return
    const t = await api.tree(activeSlug)
    setTree(t.tree || [])
  }, [activeSlug])

  const scheduleTreeRefresh = useCallback(() => {
    clearTimeout(treeRefresh.current)
    treeRefresh.current = setTimeout(() => refreshTree(), 450)
  }, [refreshTree])

  const jumpToFile = useCallback(async (path) => {
    await openFile(path)
    setView('code')
  }, [openFile])

  const startBuild = useCallback(async (slug) => {
    setPipelineRunning(true)
    setPipelineEvents([])
    setActivityLog([])
    setTabs([])
    setActiveFile(null)
    const s = await api.getSettings()
    const profile_id = s.active_profile
    await api.startBuild(slug, profile_id)
    if (!activeSlug) setActiveSlug(slug)
    setView('code')
    setAiPanelOpen(true)
  }, [activeSlug])

  const openProject = useCallback((slug) => {
    setActiveSlug(slug)
    setView('code')
    loadProject(slug)
  }, [loadProject])

  // per-project pipeline websocket
  useEffect(() => {
    if (!activeSlug) return
    refreshHealth()
    loadProject(activeSlug)
    if (wsPipes.current[activeSlug]) wsPipes.current[activeSlug].close()
    const ws = api.pipelineSocket(activeSlug)
    wsPipes.current[activeSlug] = ws
    ws.onmessage = (e) => {
      try {
        const ev = JSON.parse(e.data)
        setPipeline((prev) => applyPipelineEvent(prev, ev))
        setActivityLog((prev) => appendActivityLog(prev, ev))
        if (ev.type === 'activity' && ev.kind === 'file') {
          scheduleTreeRefresh()
          if (pipelineRunningRef.current) {
            const p = ev.detail?.path
            if (p) openFile(p)
          }
        }
        if (ev.type === 'snapshot') return
        if (ev.type === 'progress') {
          setPipelineEvents((prev) => [...prev.slice(-200), { stage: ev.stage, status: ev.status, message: ev.message, at: new Date().toISOString() }])
          // Background architect run finished — pull the fresh blueprint into the IDE.
          if (ev.stage === 'architect' && (ev.status === 'passed' || ev.status === 'failed')) {
            loadProject(activeSlug)
          }
          if (isPipelineOver(ev)) {
            setPipelineRunning(false)
            if (ev.stage === 'gate' && ev.status === 'passed') loadProject(activeSlug)
          } else if (ev.status === 'running') {
            setPipelineRunning(true)
          }
        }
        // The agent needs the user — a question or an approval gate. Open the AI dock.
        if (ev.type === 'activity' && (ev.kind === 'ask' || ev.kind === 'approval_request')) {
          setAiPanelOpen(true)
        }
      } catch {}
    }
    ws.onclose = () => { setPipelineRunning(false) }
    return () => { clearTimeout(treeRefresh.current); ws.close() }
  }, [activeSlug, refreshHealth, loadProject, scheduleTreeRefresh, openFile])

  // stop spinner when pipeline no longer running
  useEffect(() => {
    if (!activeSlug) return
    setPipelineRunning(project?.status === 'building')
  }, [project, activeSlug])

  // ── Auth state refresh on mount ──
  useEffect(() => {
    refreshAuth()
  }, [refreshAuth])

  // Real-time lane: send chat / steering / answers to the agent over the pipeline socket.
  const sendAgentMessage = useCallback((text) => {
    const t = (text || '').trim()
    if (!t) return
    const ws = wsPipes.current[activeSlugRef.current]
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'user_message', text: t }))
      return true
    }
    return false
  }, [])

  // Approval lane: answer an agent proposal (approve/skip + per-file exclusions).
  const sendApproval = useCallback((decision) => {
    const ws = wsPipes.current[activeSlugRef.current]
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'approval', ...decision }))
      return true
    }
    return false
  }, [])

  // ── Global IDE shortcuts: Ctrl+K / Ctrl+P palette, Ctrl+J AI panel, Esc closes ──
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'p')) {
        e.preventDefault()
        setPaletteOpen((o) => !o)
      } else if ((e.ctrlKey || e.metaKey) && e.key === 'j') {
        e.preventDefault()
        setAiPanelOpen((o) => !o)
      } else if ((e.ctrlKey || e.metaKey) && e.key === '`') {
        e.preventDefault()
        setTerminalOpen((o) => !o)
      } else if (e.key === 'Escape') {
        setPaletteOpen(false)
      }
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [])

  const value = useMemo(() => ({
    health, settings, refreshSettings, refreshHealth,
    projects, refreshProjects,
    activeSlug, setActiveSlug,
    project, loadProject, openProject,
    tree, refreshTree,
    view, setView,
    tabs, setTabs, activeFile, openTabs, openFile, saveFile, closeTab, jumpToFile,
    pipeline, pipelineEvents, activityLog, pipelineRunning,
    startBuild, setPipelineRunning,
    sendAgentMessage, sendApproval,
    cmdHistory, setCmdHistory,
    settingsOpen, setSettingsOpen,
    newProjectOpen, setNewProjectOpen,
    aiPanelOpen, setAiPanelOpen,
    paletteOpen, setPaletteOpen,
    terminalOpen, setTerminalOpen,
    wsPipes, wsTerms,
    isLoggedIn, setIsLoggedIn,
    user, setUser, refreshAuth,
  }), [health, settings, projects, activeSlug, project, tree, view, tabs, activeFile, pipeline, pipelineEvents,
    activityLog, pipelineRunning, cmdHistory, settingsOpen, newProjectOpen, aiPanelOpen, paletteOpen, terminalOpen,
    refreshSettings, refreshHealth, refreshProjects, loadProject, openProject, refreshTree, refreshAuth,
    openTabs, openFile, saveFile, closeTab, jumpToFile, startBuild, sendAgentMessage, sendApproval, isLoggedIn, user])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useStore() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useStore must be used within StoreProvider')
  return ctx
}

export { EMPTY_IDEA }