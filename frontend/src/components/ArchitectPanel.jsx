import { useEffect, useState } from 'react'
import { useStore, EMPTY_IDEA } from '../store.jsx'
import { api } from '../api.js'
import { IconArchitect, IconChevron, IconPlus, IconX, IconSpinner, IconCheck } from './icons.jsx'

const TEXT = 'text'
const LIST = 'list'

function ArrayField({ label, values, onChange, placeholder }) {
  const [val, setVal] = useState('')
  const add = () => {
    const v = val.trim()
    if (!v) return
    onChange([...values, v])
    setVal('')
  }
  return (
    <div className="array-field">
      <span style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: 1, color: 'var(--muted)', fontWeight: 600 }}>{label}</span>
      <div className="items">
        {values.map((v, i) => (
          <span key={i} className="item">{v}
            <button onClick={() => onChange(values.filter((_, j) => j !== i))}><IconX width={11} height={11} /></button>
          </span>
        ))}
      </div>
      <div className="array-input">
        <input style={{ flex: 1 }} value={val} placeholder={placeholder} onChange={(e) => setVal(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }} />
        <button className="btn btn-sm btn-mint" onClick={add}><IconPlus width={13} height={13} /> Add</button>
      </div>
    </div>
  )
}

function Field({ label, type = TEXT, value, onChange, placeholder, textarea }) {
  return (
    <div className="field">
      <label>{label}</label>
      {textarea ? (
        <textarea value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input type={type} value={value} placeholder={placeholder} onChange={(e) => onChange(type === 'number' ? e.target.value : e.target.value)} />
      )}
    </div>
  )
}

export default function ArchitectPanel() {
  const { project, activeSlug, loadProject, setView, refreshTree, startBuild, setNewProjectOpen } = useStore()
  const [idea, setIdea] = useState(project?.businessIdea || { ...EMPTY_IDEA })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [openMs, setOpenMs] = useState({})
  const [editing, setEditing] = useState(false)
  const [editingJson, setEditingJson] = useState(false)
  const [jsonText, setJsonText] = useState('')
  const [jsonError, setJsonError] = useState('')
  const [savingJson, setSavingJson] = useState(false)

  // The background architect run resolves through live pipeline events:
  // a fresh blueprint (passed) or a failed stage ends the waiting state.
  const bpReady = Boolean(project?.blueprint)
  useEffect(() => {
    if (loading && bpReady && !editingJson) setLoading(false)
  }, [loading, bpReady, editingJson])
  useEffect(() => {
    if (loading && project?.pipeline?.architect?.status === 'failed') setLoading(false)
  }, [loading, project])

  if (!activeSlug) {
    return (
      <div className="wrap-scroll">
        <div className="architect" style={{ display: 'grid', placeItems: 'center', height: '100%', padding: 40 }}>
          <div className="card" style={{ textAlign: 'center', maxWidth: 440, padding: 32, display: 'flex', flexDirection: 'column', gap: 14, alignItems: 'center' }}>
            <IconArchitect width={40} height={40} style={{ color: 'var(--accent)' }} />
            <h3>No Project Selected</h3>
            <p style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6 }}>
              You need an active project to use the Architect Engine. Create a new project or select an existing one to design its architectural blueprint.
            </p>
            <button className="btn btn-primary" onClick={() => setNewProjectOpen(true)}>
              <IconPlus width={15} height={15} /> Start a New Project
            </button>
          </div>
        </div>
      </div>
    )
  }

  const ideaKey = project?.updatedAt || 'fresh'
  const blueprint = project?.blueprint

  const setField = (key) => (v) => {
    if (key === 'coreFeatures') setIdea((s) => ({ ...s, [key]: v }))
    else setIdea((s) => ({ ...s, [key]: typeof v === 'object' && v?.target ? v.target.value : v }))
  }

  const saveIdea = async () => {
    setError('')
    if (!idea.projectName.trim()) {
      setError('Give the project a name so the Architect knows what to design.')
      return
    }
    setLoading(true)
    try {
      await api.updateIdea(activeSlug, idea)
      await loadProject(activeSlug)
      setIdea(idea)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  const runArchitect = async () => {
    setLoading(true)
    setError('')
    try {
      await api.updateIdea(activeSlug, idea)
      // updateIdea clears any previous blueprint server-side; sync local state so
      // the waiting spinner runs until the fresh blueprint streams back in.
      await loadProject(activeSlug)
      // Real-time mode: the architect streams its progress into the AI dock while
      // the blueprint is generated; the store reloads the project when it passes.
      await api.runArchitect(activeSlug, true)
    } catch (e) {
      setError(String(e))
      setLoading(false)
    }
  }

  const startEditJson = () => {
    setJsonText(JSON.stringify(blueprint, null, 2))
    setJsonError('')
    setEditingJson(true)
  }

  const saveJson = async () => {
    setJsonError('')
    setSavingJson(true)
    try {
      const parsed = JSON.parse(jsonText)
      await api.updateBlueprint(activeSlug, parsed)
      await loadProject(activeSlug)
      setEditingJson(false)
    } catch (e) {
      setJsonError(String(e?.message || e))
    } finally {
      setSavingJson(false)
    }
  }

  if (blueprint && !loading && editingJson) {
    return (
      <div className="wrap-scroll">
        <div className="architect">
          <div className="section-head">
            <h2>Edit Blueprint (JSON)</h2>
            <span className="spacer" />
            <button className="btn btn-sm btn-ghost" onClick={() => setEditingJson(false)}>Cancel</button>
            <button className="btn btn-sm btn-primary" onClick={saveJson} disabled={savingJson}>
              {savingJson ? <IconSpinner width={14} height={14} /> : <IconCheck width={14} height={14} />} Save blueprint
            </button>
          </div>
          {jsonError && <p style={{ color: 'var(--danger)', marginTop: 10 }}>{jsonError}</p>}
          <textarea
            value={jsonText}
            onChange={(e) => setJsonText(e.target.value)}
            spellCheck={false}
            style={{ width: '100%', minHeight: '70vh', marginTop: 12, fontFamily: 'var(--font-mono)', fontSize: 12.5, lineHeight: 1.6, background: 'var(--bg)', color: 'var(--text)', border: '1px solid var(--line)', borderRadius: 10, padding: 14, resize: 'vertical', outline: 'none' }}
          />
          <p style={{ color: 'var(--muted-2)', fontSize: 12, marginTop: 8 }}>
            Edit the blueprint JSON directly. Saving validates the structure and recomputes completeness.
          </p>
        </div>
      </div>
    )
  }

  if (blueprint && !loading && !editing && !editingJson) {
    return (
      <div className="wrap-scroll">
        <div className="architect">
          <div className="section-head">
            <h2>Architectural Blueprint</h2>
            <span className="spacer" />
            <button className="btn btn-sm btn-ghost" onClick={() => { setIdea({ ...EMPTY_IDEA, ...project.businessIdea }); setEditing(true); }}>Edit idea</button>
            <button className="btn btn-sm btn-ghost" onClick={startEditJson}>Edit JSON</button>
            <button className="btn btn-sm btn-primary" onClick={() => startBuild(activeSlug)}>Build this project</button>
          </div>

          <div className="bp-head">
            <div className="completeness-ring" style={{ '--p': blueprint.completeness || 0 }}>
              <span>{(blueprint.completeness ?? 0) + '%'}</span>
            </div>
            <div style={{ flex: 1 }}>
              <h2>{blueprint.projectName}</h2>
              <p style={{ color: 'var(--muted)', marginTop: 4 }}>{blueprint.summary}</p>
              <div className="meta">
                <span>🧩 {blueprint.coreModules?.length || 0} modules</span>
                <span>🗺 {blueprint.milestones?.length || 0} milestones</span>
                <span>⚙ {blueprint.generatedBy}</span>
              </div>
            </div>
          </div>

          <div className="card bp-section">
            <h3>🛠 Tech Stack</h3>
            <div className="kv">
              {Object.entries(blueprint.techStack || {}).filter(([k]) => k !== 'rationale').map(([k, v]) => (
                <span key={k}><span className="k">{k}</span> <span className="v">{(Array.isArray(v) ? v.join(', ') : String(v))}</span></span>
              ))}
            </div>
            {blueprint.techStack?.rationale && <p style={{ color: 'var(--muted)', marginTop: 10, fontSize: 12.5 }}><b>Why this stack:</b> {blueprint.techStack.rationale}</p>}
          </div>

          <div className="grid-2">
            <div className="card bp-section">
              <h3>🏗 System Architecture</h3>
              <pre>{blueprint.systemArchitecture}</pre>
            </div>
            <div className="card bp-section">
              <h3>🔀 Data Flow</h3>
              <pre>{blueprint.dataFlow}</pre>
            </div>
          </div>

          {blueprint.directoryStructure && (
            <div className="card bp-section">
              <h3>📁 Directory Structure</h3>
              <pre>{blueprint.directoryStructure}</pre>
            </div>
          )}

          <div className="grid-2">
            {blueprint.databaseSchema && (
              <div className="card bp-section">
                <h3>🗄 Database Schema</h3>
                <pre>{blueprint.databaseSchema}</pre>
              </div>
            )}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {blueprint.apiDesign && (
                <div className="card bp-section">
                  <h3>🔌 API Design</h3>
                  <pre>{blueprint.apiDesign}</pre>
                </div>
              )}
              {blueprint.authDesign && (
                <div className="card bp-section">
                  <h3>🔐 Authentication</h3>
                  <pre>{blueprint.authDesign}</pre>
                </div>
              )}
            </div>
          </div>

          <div className="grid-2">
            {blueprint.securityConsiderations && (
              <div className="card bp-section">
                <h3>🛡 Security</h3>
                <pre>{blueprint.securityConsiderations}</pre>
              </div>
            )}
            {blueprint.deploymentArchitecture && (
              <div className="card bp-section">
                <h3>🚀 Deployment</h3>
                <pre>{blueprint.deploymentArchitecture}</pre>
              </div>
            )}
          </div>

          <div className="section-head"><h3 style={{ fontSize: 17 }}>Core Modules</h3></div>
          <div className="module-grid">
            {(blueprint.coreModules || []).map((m) => (
              <div key={m.id} className="module">
                <h4><span className="mid">{m.id}</span> {m.name}</h4>
                <p>{m.purpose}</p>
                <ul>{m.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
                {m.acceptance?.length > 0 && (
                  <div style={{ marginTop: 8 }}><b style={{ fontSize: 11, color: 'var(--accent)', textTransform: 'uppercase', letterSpacing: 1 }}>Acceptance</b>
                    <ul>{m.acceptance.map((a) => <li key={a} style={{ color: 'var(--muted)' }}>✓ {a}</li>)}</ul>
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="section-head"><h3 style={{ fontSize: 17 }}>Build Order & Milestones</h3></div>
          <div className="stage-list">
            {[...(blueprint.buildOrder || [])].map((mid) => blueprint.milestones.find((m) => m.id === mid)).filter(Boolean).concat(
              blueprint.milestones?.filter((m) => !(blueprint.buildOrder || []).includes(m.id)) || []
            ).map((m) => (
              <div key={m.id} className="milestone">
                <div className="ms-head" onClick={() => setOpenMs((o) => ({ ...o, [m.id]: !o[m.id] }))}>
                  <span className="chev"><IconChevron open={openMs[m.id]} width={14} height={14} /></span>
                  <span className="mid">{m.id}</span>
                  <span className="t">{m.name}</span>
                </div>
                {openMs[m.id] && (
                  <div className="ms-body">
                    <div><h5>Objective</h5><p style={{ fontSize: 13 }}>{m.objective}</p></div>
                    {m.tasks?.length > 0 && <div><h5>Tasks</h5><ul>{m.tasks.map((t) => <li key={t}>— {t}</li>)}</ul></div>}
                    {m.filesToCreate?.length > 0 && <div><h5>Files to create</h5><ul>{m.filesToCreate.map((f) => <li key={f}>📄 {f}</li>)}</ul></div>}
                    {m.definitionsOfDone?.length > 0 && <div><h5>Definition of done</h5><ul className="dod">{m.definitionsOfDone.map((d) => <li key={d}>✓ {d}</li>)}</ul></div>}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="wrap-scroll">
      <div className="architect">
        <div className="section-head">
          <h2>Architect Intake Form</h2>
          <span className="spacer" />
          {project?.blueprint && <button className="btn btn-sm btn-ghost" onClick={() => setEditing(false)}>Back to blueprint</button>}
          {project && <button className="btn btn-sm btn-ghost" onClick={async () => { await api.updateIdea(activeSlug, idea); await loadProject(activeSlug); }}>Save idea</button>}
        </div>

        <div className="card">
          <div className="sub" style={{ lineHeight: 1.6 }}>
            Describe your business idea in plain words. The <b>Architect Agent</b> turns this into a complete,
            unambiguous blueprint that any engineer can build without asking questions.
          </div>
          <div className="form-grid">
            <Field label="Project name" value={idea.projectName} onChange={setField('projectName')} placeholder="e.g. Acme CRM" />
            <Field label="Platform" value={idea.platform} onChange={setField('platform')} placeholder="Web App" />
            <Field label="One-liner" value={idea.oneLiner} onChange={setField('oneLiner')} placeholder="CRM for pet grooming salons" />
            <Field label="Business model" value={idea.businessModel} onChange={setField('businessModel')} placeholder="SaaS subscription" />
            <div className="full">
              <Field label="Problem being solved" textarea value={idea.problem} onChange={setField('problem')} placeholder="Salons lose track of customers and appointments…" />
              <div style={{ height: 12 }} />
              <Field label="Target users / customers" textarea value={idea.targetUsers} onChange={setField('targetUsers')} placeholder="small grooming salons, independent barbers…" />
            </div>
            <div className="full">
              <ArrayField label="Core features" values={idea.coreFeatures} onChange={setField('coreFeatures')} placeholder="e.g. appointment booking" />
            </div>
            <div className="full">
              <ArrayField label="Integrations (optional)" values={idea.integrations} onChange={(v) => setIdea((s) => ({ ...s, integrations: v }))} placeholder="e.g. Stripe, Google Calendar" />
            </div>
            <div className="full">
              <ArrayField label="Constraints (optional)" values={idea.constraints} onChange={(v) => setIdea((s) => ({ ...s, constraints: v }))} placeholder="e.g. must run on cheap VPS" />
            </div>
            <Field label="Competitive / skill comfort" value={idea.teamSkill} onChange={setField('teamSkill')} placeholder="Beginner" />
            <Field label="Timeline" value={idea.timeline} onChange={setField('timeline')} placeholder="1-3 months" />
            <div className="full">
              <Field label="Success criteria" textarea value={idea.successCriteria} onChange={setField('successCriteria')} placeholder="What does done look like? e.g. 100 paying customers" />
            </div>
          </div>
          {error && <p className="error" style={{ color: 'var(--danger)', marginTop: 12 }}>{error}</p>}
          <div style={{ display: 'flex', gap: 12, marginTop: 20, alignItems: 'center' }}>
            <button className="btn btn-primary" onClick={runArchitect} disabled={loading}>
              {loading ? <><IconSpinner width={16} height={16} /> Designing…</> : <><IconArchitect width={16} height={16} /> Run Architect Engine</>}
            </button>
            <button className="btn btn-ghost" onClick={saveIdea} disabled={loading}>Save idea</button>
            <span style={{ color: 'var(--muted-2)', fontSize: 12.5 }}>
              {loading ? 'The Architect is working its magic…' : 'Architect runs offline if no AI key is configured yet.'}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}