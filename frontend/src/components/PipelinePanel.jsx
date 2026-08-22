import { useStore } from '../store.jsx'
import { IconArchitect, IconBuild, IconFlow, IconTerminal, IconCheck, IconX, IconSpinner, IconWarn, IconPlay } from './icons.jsx'

const STAGES = [
  { id: 'architect', name: 'Architect Engine', desc: 'Business idea → complete blueprint', icon: IconArchitect },
  { id: 'builder', name: 'Builder Engine', desc: 'Blueprint → real code, milestone by milestone', icon: IconBuild },
  { id: 'review', name: 'Review Engine', desc: 'Static checks + frontier-model code review', icon: IconFlow },
  { id: 'quality', name: 'Quality Engine', desc: 'Install, lint, test, typecheck', icon: IconTerminal },
  { id: 'docs', name: 'Docs Engine', desc: 'README, architecture & API documentation', icon: IconFlow },
  { id: 'package', name: 'Package Engine', desc: 'Production artifact & container image', icon: IconBuild },
  { id: 'deploy', name: 'Deploy Engine', desc: 'Dockerfile, compose & deploy bundle', icon: IconFlow },
  { id: 'gate', name: 'Production Gate', desc: 'Final readiness verdict', icon: IconCheck },
]

function StageIcon({ status }) {
  const map = { running: <IconSpinner width={17} height={17} />, passed: <IconCheck width={16} height={16} />, failed: <IconX width={16} height={16} />, warning: <IconWarn width={16} height={16} /> }
  return map[status] || <span style={{ width: 16, height: 16 }} />
}

export default function PipelinePanel() {
  const { project, pipeline, pipelineEvents, startBuild, pipelineRunning, activeSlug } = useStore()

  const statusColor = {
    running: 'var(--warn)', passed: 'var(--ok)', failed: 'var(--danger)', warning: 'var(--warn)',
  }

  return (
    <div className="wrap-scroll">
      <div className="pipeline">
        <div className="section-head">
          <h2>Engine Pipeline</h2>
          <span className="spacer" />
          <span className="chip"><span className={`status-dot ${pipelineRunning ? 'building' : project?.status === 'ready' ? 'ready' : 'idea'}`} />
            {pipelineRunning ? 'pipeline running' : project?.status === 'ready' ? 'production ready' : 'idle'}
          </span>
          <button className="btn btn-sm btn-primary" onClick={() => startBuild(activeSlug)} disabled={pipelineRunning}>
            <IconPlay width={14} height={14} /> {pipelineRunning ? 'Running…' : 'Run pipeline'}
          </button>
        </div>

        <div className="stage-list">
          {STAGES.map((s) => {
            const st = pipeline[s.id]?.status
            return (
              <div key={s.id} className={`stage ${st || ''}`}>
                <div className="icon"><s.icon width={17} height={17} /></div>
                <div className="sc">
                  <div className="t">
                    <span style={{ color: statusColor[st] }}><StageIcon status={st} /></span>
                    {s.name}
                  </div>
                  <div className="m">{s.desc}</div>
                  {pipeline[s.id]?.message && <div className="m" style={{ color: 'var(--accent)', marginTop: 2 }}>{pipeline[s.id].message}</div>}
                  {pipeline[s.id]?.detail && s.id === 'review' && pipeline[s.id].detail.issues?.length > 0 && (
                    <div className="detail">
                      {pipeline[s.id].detail.issues.slice(0, 5).map((i, idx) => (
                        <div key={idx}>[{i.severity}] {i.file}: {String(i.issue).slice(0, 140)}</div>
                      ))}
                    </div>
                  )}
                  {s.id === 'builder' && pipeline[s.id]?.detail?.count && (
                    <div className="detail">{pipeline.builder.detail.count} files written · {pipeline.builder.detail.mode}</div>
                  )}
                  {s.id === 'deploy' && pipeline[s.id]?.detail?.files && (
                    <div className="detail">{pipeline.deploy.detail.files.join(' · ')}</div>
                  )}
                </div>
              </div>
            )
          })}
        </div>

        <div className="card">
          <div className="section-head" style={{ marginBottom: 0 }}>
            <h3 style={{ fontSize: 15 }}>Live feed</h3>
          </div>
          <div className="pipe-log">
            {pipelineEvents.length === 0 && <span className="muted-text">Engine events will stream here as the pipeline runs.</span>}
            {pipelineEvents.map((e, i) => (
              <div key={i} className="pipe-msg">
                <span className={`st ${e.status}`}>[{e.stage}]</span>
                <span>{e.message}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}