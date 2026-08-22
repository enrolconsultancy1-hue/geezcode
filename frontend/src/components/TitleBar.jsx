import { useStore } from '../store.jsx'
import { api } from '../api.js'
import { useToast } from './ToastProvider.jsx'
import { Logo, IconArchitect, IconSearch, IconModels } from './icons.jsx'

const statusMeta = {
  idea: ['idea', 'Draft'],
  architected: ['architected', 'Architected'],
  building: ['building', 'Building'],
  ready: ['ready', 'Ready'],
  failed: ['failed', 'Failed'],
}

const stageLabel = {
  architect: 'Architect', builder: 'Builder', review: 'Review', quality: 'Quality',
  docs: 'Docs', package: 'Package', deploy: 'Deploy', gate: 'Pipeline',
}

export default function TitleBar() {
  const { project, activeSlug, pipeline, settings, setSettingsOpen, setPaletteOpen } = useStore()
  const { add } = useToast()
  const status = project?.status || 'idea'
  const [dot, label] = statusMeta[status] || ['idea', 'Idea']
  const runningStages = Object.entries(pipeline).filter(([, v]) => v?.status === 'running').map(([k]) => k)

  const activeProfile = (settings?.profiles || []).find((p) => p.id === settings?.active_profile)
  const model = activeProfile?.builder_model || activeProfile?.model || null

  const handleExport = async () => {
    if (!activeSlug) return
    const { project } = await api.exportProject(activeSlug)
    const blob = new Blob([JSON.stringify(project, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${activeSlug}.geezcode.json`
    a.click()
    URL.revokeObjectURL(url)
    add({ title: 'Project exported', description: `${activeSlug}.geezcode.json`, status: 'ok' })
  }

  return (
    <header className="titlebar">
      <div className="brand">
        <Logo size={42} />
        <span>geezcodE</span>
      </div>
      {activeSlug && project && (
        <div className="title-proj">
          <span className="dot" />
          {project.name}
        </div>
      )}
      <div className="title-spacer" />
      <div className="title-right">
        {runningStages.length > 0 && (
          <span className="chip"><span className="status-dot building" />{runningStages.map((s) => stageLabel[s]).join(' + ')}</span>
        )}
        <span className="chip"><span className={`status-dot ${dot}`} />{label}</span>
        {model && (
          <button className="chip model-chip" title="Active AI model — click to change in Settings" onClick={() => setSettingsOpen(true)}>
            <IconModels width={13} height={13} />
            <code>{model}</code>
          </button>
        )}
        <button className="iconbtn" onClick={() => setPaletteOpen(true)} title="Command palette (Ctrl+K)">
          <IconSearch width={16} height={16} />
        </button>
        {activeSlug && (
          <button className="iconbtn" onClick={handleExport} title="Export project">
            <IconArchitect width={16} height={16} />
          </button>
        )}
      </div>
    </header>
  )
}