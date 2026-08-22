import { useState } from 'react'
import { useStore, EMPTY_IDEA } from '../store.jsx'
import { api } from '../api.js'
import { IconX, IconPlus, IconSpinner } from './icons.jsx'

export default function NewProjectModal() {
  const { newProjectOpen, setNewProjectOpen, refreshProjects, openProject } = useStore()
  const [form, setForm] = useState({ ...EMPTY_IDEA })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [inputs, setInputs] = useState({ coreFeatures: '', integrations: '', constraints: '', compliance: '' })

  if (!newProjectOpen) return null

  const set = (k) => (v) => setForm((s) => ({ ...s, [k]: v }))
  const addItem = (k) => () => {
    const v = (inputs[k] || '').trim()
    if (!v) return
    setForm((s) => ({ ...s, [k]: [...s[k], v] }))
    setInputs((s) => ({ ...s, [k]: '' }))
  }
  const removeItem = (k) => (idx) => () => setForm((s) => ({ ...s, [k]: s[k].filter((_, i) => i !== idx) }))

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (!form.projectName.trim()) return setError('Name your project first.')
    if (form.coreFeatures.length === 0) setForm((s) => ({ ...s, coreFeatures: ['Core workflow'] }))
    setSaving(true)
    try {
      const res = await api.createProject({
        name: form.projectName,
        businessIdea: { ...form, coreFeatures: form.coreFeatures.length ? form.coreFeatures : ['Core workflow'] }
      })
      const slug = res.project?.slug
      if (slug) {
        openProject(slug)
        setNewProjectOpen(false)
        await refreshProjects()
      }
    } catch (err) {
      setError(String(err))
    } finally {
      setSaving(false)
    }
  }

  const chip = (label, k, placeholder) => (
    <div className="field full" key={k}>
      <label>{label}</label>
      <div className="items" style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
        {form[k].map((v, i) => (
          <span key={i} className="item" style={{ background: 'var(--panel-3)', border: '1px solid var(--line-2)', borderRadius: 999, padding: '4px 12px', fontSize: 12.5, display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--text)' }}>
            {v}
            <button type="button" onClick={removeItem(k)(i)} style={{ color: 'var(--muted-2)' }}><IconX width={11} height={11} /></button>
          </span>
        ))}
      </div>
      <div style={{ display: 'flex', gap: 8 }}>
        <input
          style={{ flex: 1, background: 'var(--bg)', border: '1px solid var(--line)', color: 'var(--text)', borderRadius: 9, padding: '9px 12px', fontSize: 13.5, outline: 'none' }}
          value={inputs[k]}
          placeholder={placeholder}
          onChange={(e) => setInputs((s) => ({ ...s, [k]: e.target.value }))}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addItem(k)(); } }}
        />
        <button type="button" className="btn btn-sm btn-mint" onClick={addItem(k)}><IconPlus width={13} height={13} /> Add</button>
      </div>
    </div>
  )

  return (
    <div className="modal-back" onClick={() => setNewProjectOpen(false)}>
      <div className="modal wide" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>Start a New Project — Architect Intake</h2>
          <span className="spacer" />
          <button className="iconbtn" onClick={() => setNewProjectOpen(false)}><IconX width={16} height={16} /></button>
        </div>
        <form onSubmit={submit}>
          <div className="modal-body" style={{ gap: 16 }}>
            <div className="sub" style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6 }}>
              Define your software concept. The <b style={{ color: 'var(--accent)' }}>Architect Engine</b> will analyze these requirements and generate a comprehensive enterprise blueprint.
            </div>
            <div className="setting-fields" style={{ gap: 16 }}>
              <div className="full">
                <label>1. Project Name *</label>
                <input autoFocus value={form.projectName} onChange={(e) => set('projectName')(e.target.value)} placeholder="e.g. ACM CRM" />
              </div>
              <div className="full">
                <label>2. One-Liner Description</label>
                <input value={form.oneLiner} onChange={(e) => set('oneLiner')(e.target.value)} placeholder="A high-performance modern CRM for sales teams" />
              </div>
              <div>
                <label>3. Problem Being Solved</label>
                <textarea value={form.problem} onChange={(e) => set('problem')(e.target.value)} placeholder="Disconnected customer touchpoints and scattered data…" style={{ minHeight: 72 }} />
              </div>
              <div>
                <label>4. Target Users / Customers</label>
                <textarea value={form.targetUsers} onChange={(e) => set('targetUsers')(e.target.value)} placeholder="Sales reps, account managers, revenue leaders…" style={{ minHeight: 72 }} />
              </div>
              {chip('5. Core Features 📦', 'coreFeatures', 'e.g. Kanban pipeline tracking')}
              {chip('6. Integrations 🔌 (optional)', 'integrations', 'e.g. Stripe, SendGrid, PostgreSQL')}
              <div>
                <label>7. Platform</label>
                <select value={form.platform} onChange={(e) => set('platform')(e.target.value)}>
                  {['Web App', 'Mobile App (PWA)', 'Desktop App', 'API / Backend', 'CLI Tool', 'Marketplace'].map((o) => <option key={o}>{o}</option>)}
                </select>
              </div>
              <div>
                <label>8. Business Model</label>
                <input value={form.businessModel} onChange={(e) => set('businessModel')(e.target.value)} placeholder="SaaS subscription" />
              </div>
              <div>
                <label>9. Monetization</label>
                <input value={form.monetization} onChange={(e) => set('monetization')(e.target.value)} placeholder="Tiered monthly plans ($29/$99)" />
              </div>
              <div>
                <label>10. Tech Stack Preference</label>
                <input value={form.techPreferences} onChange={(e) => set('techPreferences')(e.target.value)} placeholder="TypeScript, React, Node, SQLite" />
              </div>
              {chip('11. Constraints (optional)', 'constraints', 'e.g. Lightweight Docker container')}
              {chip('12. Compliance (optional)', 'compliance', 'e.g. GDPR, SOC2 basic')}
              <div>
                <label>13. Team Skill</label>
                <select value={form.teamSkill} onChange={(e) => set('teamSkill')(e.target.value)}>
                  {['Beginner', 'Intermediate', 'Expert'].map((o) => <option key={o}>{o}</option>)}
                </select>
              </div>
              <div>
                <label>14. Timeline</label>
                <select value={form.timeline} onChange={(e) => set('timeline')(e.target.value)}>
                  {['1-3 months', '3-6 months', '6+ months', 'Weekend MVP'].map((o) => <option key={o}>{o}</option>)}
                </select>
              </div>
              <div className="full">
                <label>15. Success Criteria</label>
                <textarea value={form.successCriteria} onChange={(e) => set('successCriteria')(e.target.value)} placeholder="What does 100% production ready look like?" style={{ minHeight: 56 }} />
              </div>
              {error && <p className="full" style={{ color: 'var(--danger)', fontSize: 13, fontWeight: 500 }}>{error}</p>}
            </div>
          </div>
          <div className="modal-foot">
            <button type="button" className="btn btn-ghost" onClick={() => setNewProjectOpen(false)}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? <IconSpinner width={15} height={15} /> : <IconPlus width={15} height={15} />} Create & Open IDE
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}