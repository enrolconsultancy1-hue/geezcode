import { useStore } from '../store.jsx'
import { IconArchitect, IconBuild, IconFlow } from './icons.jsx'

function FlowNode({ n, items, color }) {
  return (
    <div className="card bp-section" style={{ borderColor: 'var(--line-2)', minWidth: 200 }}>
      <h3 style={{ color: color || 'var(--accent)', textTransform: 'uppercase', fontSize: 12, letterSpacing: 1.5 }}>
        {n}
      </h3>
      <ul style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 10 }}>
        {items.map((i) => (
          <li key={i} style={{ listStyle: 'none', fontSize: 13, color: 'var(--text)' }}>→ {i}</li>
        ))}
      </ul>
    </div>
  )
}

export default function SystemPanel() {
  const { project } = useStore()
  const bp = project?.blueprint
  if (!bp) return (
    <div className="wrap-scroll"><div className="pipeline">
      <div className="section-head"><h2>System Canvas</h2></div>
      <div className="card" style={{ color: 'var(--muted)' }}>
        Run the <b style={{ color: 'var(--accent)' }}>Architect Engine</b> first to see the system architecture, data flows and deployment design here.
      </div>
    </div></div>
  )
  return (
    <div className="wrap-scroll">
      <div className="pipeline">
        <div className="section-head"><h2>System Canvas</h2>
          <span className="spacer" />
          <span className="chip">{bp.coreModules?.length} modules · {bp.milestones?.length} milestones</span>
        </div>
        <div style={{ display: 'flex', gap: 14, overflowX: 'auto', paddingBottom: 8 }}>
          <FlowNode n="User" items={['Signs up', 'Logs in', 'Uses core features']} color="var(--accent-2)" />
          <FlowNode n="Frontend" items={['Serves UI', 'Auth state', 'API calls']} />
          <FlowNode n="API" items={['Auth middleware', 'Validation', 'Business rules']} />
          {bp.techStack?.databases?.length > 0 && (
            <FlowNode n="Data" items={bp.techStack.databases.slice(0, 4)} color="var(--warn)" />
          )}
          <FlowNode n="Infra" items={['Container', 'CI/CD', 'CDN / Host']} color="var(--danger)" />
        </div>
        <div className="card bp-section">
          <h3>Architecture</h3>
          <pre style={{ whiteSpace: 'pre-wrap' }}>{bp.systemArchitecture || '—'}</pre>
        </div>
        <div className="card bp-section">
          <h3>Deployment Pipeline</h3>
          <pre style={{ whiteSpace: 'pre-wrap' }}>{bp.deploymentArchitecture || '—'}</pre>
        </div>
      </div>
    </div>
  )
}