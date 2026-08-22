import { useEffect } from 'react'
import { StoreProvider, useStore } from './store.jsx'
import { ToastProvider } from './components/ToastProvider.jsx'
import { CommandPalette } from './components/CommandPalette.jsx'
import TitleBar from './components/TitleBar.jsx'
import ActivityBar from './components/ActivityBar.jsx'
import Explorer from './components/Explorer.jsx'
import Welcome from './components/Welcome.jsx'
import ArchitectPanel from './components/ArchitectPanel.jsx'
import PipelinePanel from './components/PipelinePanel.jsx'
import ActivityPanel from './components/ActivityPanel.jsx'
import SystemPanel from './components/SystemPanel.jsx'
import EditorPane from './components/EditorPane.jsx'
import SettingsModal from './components/SettingsModal.jsx'
import NewProjectModal from './components/NewProjectModal.jsx'

function Shell() {
  const { view, refreshProjects, refreshSettings, refreshHealth, activeSlug } = useStore()

  useEffect(() => {
    refreshProjects()
    refreshSettings()
    refreshHealth()
    const t = setInterval(refreshHealth, 15000)
    return () => clearInterval(t)
  }, [refreshProjects, refreshSettings, refreshHealth])

  return (
    <div className="app">
      <TitleBar />
      <div className="body">
        <ActivityBar />
        {view === 'code' && activeSlug && <Explorer />}
        <main className="main">
          {view === 'welcome' && <Welcome />}
          {view === 'architect' && <ArchitectPanel />}
          {view === 'pipeline' && <PipelinePanel />}
          {view === 'activity' && <ActivityPanel />}
          {view === 'flow' && <SystemPanel />}
          {view === 'code' && activeSlug && <EditorPane />}
        </main>
      </div>
      <SettingsModal />
      <NewProjectModal />
      <CommandPalette />
    </div>
  )
}

export default function App() {
  return (
    <StoreProvider>
      <ToastProvider>
        <Shell />
      </ToastProvider>
    </StoreProvider>
  )
}