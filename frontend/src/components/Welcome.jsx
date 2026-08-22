import { useStore } from '../store.jsx'
import { EMPTY_IDEA } from '../store.jsx'
import { useState, useRef } from 'react'
import { api } from '../api.js'
import { Logo, IconArchitect, IconBuild, IconFlow, IconTerminal, IconPlus, IconGear, IconMail, IconLogin, IconLogout, IconTrash } from './icons.jsx'
import LoginSignupModal from './LoginSignupModal.jsx'

export default function Welcome() {
  const { projects, setActiveSlug, openProject, setNewProjectOpen, refreshProjects, isLoggedIn, refreshAuth } = useStore()
  const [draft, setDraft] = useState({ ...EMPTY_IDEA, projectName: '' })
  const [loginOpen, setLoginOpen] = useState(false)
  const [signupOpen, setSignupOpen] = useState(false)

  const create = async () => {
    if (!draft.projectName.trim()) return
    const res = await api.createProject({ name: draft.projectName, businessIdea: draft })
    const slug = res.project?.slug
    if (slug) {
      setActiveSlug(slug)
      openProject(slug)
      setNewProjectOpen(true)
    }
  }

  const onImport = async (file) => {
    if (!file) return
    const text = await file.text()
    let data
    try { data = JSON.parse(text) } catch { alert('Invalid project file'); return }
    const project = data.project || data
    if (!project?.slug) { alert('Not a valid project export'); return }
    const r = await api.importProject({ project })
    await refreshProjects()
  }

  const onLogout = async () => {
    await api.logout()
    await refreshAuth()
  }

  const deleteProj = async (slug, e) => {
    e.stopPropagation()
    if (!window.confirm(`Delete project "${slug}"?`)) return
    await api.deleteProject(slug)
    await refreshProjects()
  }

  const clearWorkspace = async () => {
    if (!window.confirm('Delete ALL projects and workspaces? This cannot be undone.')) return
    for (const p of projects) {
      await api.deleteProject(p.slug)
    }
    await refreshProjects()
  }

  return (
    <div className="wrap-scroll">
      <div className="welcome">
        <section className="hero">
          <h1>Greetings, <span className="g">vibe coder</span>.</h1>
          <p>
            You don't start with code. You start with an <b style={{ color: 'var(--accent)' }}>IDEA</b>.<br />
            <b>geezcodE</b> runs it through its <b style={{ color: 'var(--accent-2)' }}>Architect Engine</b> to produce a complete,
            unambiguous architectural blueprint — then its engine pipeline builds, reviews, tests and packages
            the project all the way to <b>production ready</b>, with any frontier model you plug in.
          </p>
          <div className="pill-row">
            <span className="pill"><b>01</b> Capture your business idea</span>
            <span className="pill"><b>02</b> Architect designs the blueprint</span>
            <span className="pill"><b>03</b> Builder agent writes real code</span>
            <span className="pill"><b>04</b> Engines verify → deploy-ready</span>
          </div>
          <div style={{ display: 'flex', gap: 12, marginTop: 12 }}>
            {isLoggedIn ? (
              <>
                <button className="btn btn-primary" onClick={() => setNewProjectOpen(true)}>
                  <IconPlus width={16} height={16} /> Start a project
                </button>
                <button className="btn btn-ghost" onClick={onLogout}><IconLogout width={16} height={16} /> Logout</button>
              </>
            ) : (
              <>
                <button className="btn btn-primary" onClick={() => setLoginOpen(true)}>
                  <IconLogin width={16} height={16} /> Login
                </button>
                <button className="btn btn-ghost" onClick={() => setSignupOpen(true)}>
                  <IconMail width={16} height={16} /> Signup
                </button>
              </>
            )}
            <LoginSignupModal open={loginOpen} setOpen={setLoginOpen} mode="login" />
            <LoginSignupModal open={signupOpen} setOpen={setSignupOpen} mode="signup" />
          </div>
        </section>

        {isLoggedIn && (
          <section>
            <div className="section-head">
              <h2>Your projects</h2>
              <span className="spacer" />
              {projects.length > 0 && (
                <button className="btn btn-sm btn-ghost" style={{ color: 'var(--danger)', borderColor: 'rgba(255,93,108,.3)' }} onClick={clearWorkspace}>
                  <IconTrash width={13} height={13} /> Clear workspace
                </button>
              )}
              <button className="btn btn-sm btn-ghost" onClick={() => setNewProjectOpen(true)}>
                <IconPlus width={14} height={14} /> New
              </button>
            </div>
            <div className="project-grid">
              {projects.map((p) => (
                <div key={p.slug} className="card project-card" onClick={() => openProject(p.slug)} style={{ position: 'relative' }}>
                  <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
                    <h3 style={{ flex: 1 }}>{p.name}</h3>
                    <button className="iconbtn" title="Delete project" onClick={(e) => deleteProj(p.slug, e)} style={{ padding: 4, color: 'var(--muted-2)' }}>
                      <IconTrash width={14} height={14} />
                    </button>
                  </div>
                  <div className="idealine">
                    <span>{p.businessIdea?.oneLiner || 'No description yet'}</span>
                    <span style={{ color: 'var(--accent)', textTransform: 'uppercase', fontSize: 10.5, letterSpacing: 1 }}>{p.status}</span>
                  </div>
                  <div className="tags">
                    {(p.businessIdea?.coreFeatures || []).slice(0, 4).map((f) => <span key={f}>{f}</span>)}
                    <span>{p.businessIdea?.platform || 'Web App'}</span>
                  </div>
                </div>
              ))}
              {projects.length === 0 && (
                <div className="card" style={{ borderStyle: 'dashed', display: 'grid', placeItems: 'center', padding: 40, color: 'var(--muted)' }}>
                  No projects yet. Click <b style={{ color: 'var(--accent)' }}>New</b> or <b style={{ color: 'var(--accent)' }}>Start a project</b> to begin.
                </div>
              )}
            </div>
          </section>
        )}

        <section className="feat-cards">
          <div className="card">
            <h3><IconArchitect width={18} height={18} /> Architect Engine</h3>
            <p>The differentiator. Your business idea is turned into a complete blueprint — system architecture, data model, API design, module specs, milestones and build order — with a Zero-Question Guarantee for any builder.</p>
          </div>
          <div className="card">
            <h3><IconBuild width={18} height={18} /> Builder Engine</h3>
            <p>An agentic frontier model consumes the blueprint and writes the actual repository — real code, configs, tests and infrastructure — milestone by milestone until every definition of done is met.</p>
          </div>
          <div className="card">
            <h3><IconFlow width={18} height={18} /> Engine Pipeline</h3>
            <p>Architect → Builder → Review → Quality → Docs → Package. Internally connected engines gate the project until it is production ready — no hand-offs, no guesswork.</p>
          </div>
        </section>
      </div>
    </div>
  )
}