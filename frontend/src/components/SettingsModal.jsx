import { useEffect, useState } from 'react'
import { useStore } from '../store.jsx'
import { api } from '../api.js'
import { IconX, IconSpinner, IconCheck } from './icons.jsx'

export default function SettingsModal() {
  const { refreshSettings, settingsOpen, setSettingsOpen } = useStore()
  const [profiles, setProfiles] = useState([])
  const [activeProfile, setActiveProfile] = useState('openrouter')
  const [edit, setEdit] = useState(null)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState(null)
  const [models, setModels] = useState([])
  const [modelsLoading, setModelsLoading] = useState(false)
  const [modelsError, setModelsError] = useState(null)

  useEffect(() => {
    if (settingsOpen) {
      api.getSettings().then((s) => {
        setProfiles(s.profiles || [])
        setActiveProfile(s.active_profile || 'openrouter')
        setEdit(null)
        setTestResult(null)
      })
    }
  }, [settingsOpen])

  if (!settingsOpen) return null

  const patch = (k) => (e) => setProfiles((ps) => ps.map((p) => (p.id === edit.id ? { ...p, [k]: e.target.value } : p)))

  const current = edit ? (profiles.find((p) => p.id === edit.id) || edit) : null

  const save = async () => {
    await api.saveSettings({ active_profile: activeProfile, profiles })
    await refreshSettings()
    setSettingsOpen(false)
  }

  const test = async () => {
    if (!edit) return
    setTesting(true)
    setTestResult(null)
    try {
      const r = await api.testProvider(current)
      setTestResult(r)
    } catch (err) {
      setTestResult({ ok: false, message: 'Test failed: ' + (err.message || 'unknown error') })
    }
    setTesting(false)
  }

  const fetchModels = async () => {
    if (!current) return
    setModelsLoading(true)
    setModelsError(null)
    setModels([])
    try {
      const r = await api.listProviderModels(current)
      if (r.ok && Array.isArray(r.models)) {
        setModels(r.models)
      } else {
        setModelsError(r.message || 'Could not fetch models')
      }
    } catch (err) {
      setModelsError('Fetch failed: ' + (err.message || 'unknown error'))
    }
    setModelsLoading(false)
  }

  const selected = profiles.find((p) => p.id === activeProfile) || null

  return (
    <div className="modal-back" onClick={() => setSettingsOpen(false)}>
      <div className="modal" onClick={(e) => e.stopPropagation()} style={{ width: 'min(760px, 100%)' }}>
        <div className="modal-head">
          <h2>Settings — AI Providers</h2>
          <span className="spacer" />
          <button className="iconbtn" onClick={() => setSettingsOpen(false)}><IconX width={16} height={16} /></button>
        </div>
        {!edit ? (
          <>
            <div className="modal-body">
              <div className="sub" style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6 }}>
                Pick the frontier model that will act as your <b style={{ color: 'var(--accent)' }}>Architect</b> and
                <b style={{ color: 'var(--accent-2)' }}> Builder Engineer</b>. Keys stay on your machine.
              </div>
              {profiles.map((p) => {
  const isSelected = p.id === activeProfile;
  const handleClick = () => {
    setActiveProfile(p.id);
    setEdit(p.id === activeProfile ? p : null);
  };
  return (
    <div key={p.id} className={`provider-row ${isSelected ? 'selected' : ''}`} onClick={handleClick}>
      <div>
        <div className="pname">{p.label}</div>
        <div className="pmodel">{p.model}{p.architect_model ? ` · architect: ${p.architect_model}` : ''}</div>
        <div className="pmodel" style={{ color: p.api_key ? 'var(--ok)' : 'var(--warn)' }}>
          {p.api_key ? 'key set' : 'no key (offline architect + scaffold mode)'}
        </div>
      </div>
      <span className="radio" />
    </div>
  )
})}
            </div>
            <div className="modal-foot">
              <button className="btn btn-ghost" onClick={() => setSettingsOpen(false)}>Cancel</button>
              <button className="btn btn-primary" onClick={() => setEdit(selected ? selected : null)}>Configure active provider</button>
              <button className="btn btn-primary" onClick={save}>Save settings</button>
            </div>
          </>
        ) : (
          <>
            <div className="modal-body">
              <div className="sub" style={{ color: 'var(--muted)', fontSize: 13 }}>Configuring <b>{current.label}</b></div>
              <div className="setting-fields">
                <div className="field">
                  <label>API Key</label>
                  <input value={current.api_key.startsWith('••') ? '' : current.api_key} placeholder="sk-..." onChange={patch('api_key')} />
                  <span style={{ fontSize: 11.5, color: 'var(--muted-2)' }}>{current.api_key ? '✓ key stored in local settings' : 'Leave blank to use offline architect + scaffold engine.'}</span>
                </div>
                <div className="field">
                  <label>Base URL</label>
                  <input value={current.base_url || ''} onChange={patch('base_url')} />
                </div>
                <div className="field">
                  <label>Model (default)</label>
                  <input value={current.model || ''} onChange={patch('model')} list="model-options" />
                </div>
                <div className="field">
                  <label>Architect model</label>
                  <input value={current.architect_model || current.model || ''} onChange={patch('architect_model')} list="model-options" />
                </div>
                <div className="field">
                  <label>Builder model</label>
                  <input value={current.builder_model || current.model || ''} onChange={patch('builder_model')} list="model-options" />
                </div>
              </div>
              <div style={{ marginTop: 12 }}>
                <button type="button" className="btn btn-ghost" onClick={fetchModels} disabled={modelsLoading}>
                  {modelsLoading ? 'Fetching models…' : 'Fetch available models'}
                </button>
                {modelsError && (
                  <div style={{ marginTop: 8, color: 'var(--danger)', fontSize: 12.5 }}>✗ {modelsError}</div>
                )}
                {models.length > 0 && (
                  <div style={{ marginTop: 8, maxHeight: 220, overflowY: 'auto', border: '1px solid var(--border)', borderRadius: 8, padding: 6 }}>
                    {models.map((m) => (
                      <div key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '5px 6px', fontSize: 12.5, borderBottom: '1px solid var(--border)' }}>
                        <span style={{ flex: 1, fontFamily: 'var(--mono, monospace)' }}>{m.id}</span>
                        {(m.input_limit || m.output_limit) ? (
                          <span style={{ color: 'var(--muted-2)', fontSize: 11 }}>
                            {m.input_limit ? Math.round(m.input_limit / 1000) + 'k in' : ''}{m.input_limit && m.output_limit ? ' / ' : ''}{m.output_limit ? Math.round(m.output_limit / 1000) + 'k out' : ''}
                          </span>
                        ) : null}
                        <button type="button" className="btn btn-ghost" style={{ fontSize: 11, padding: '2px 6px' }} onClick={() => patch('model')({ target: { value: m.id } })}>Default</button>
                        <button type="button" className="btn btn-ghost" style={{ fontSize: 11, padding: '2px 6px' }} onClick={() => patch('architect_model')({ target: { value: m.id } })}>Architect</button>
                        <button type="button" className="btn btn-ghost" style={{ fontSize: 11, padding: '2px 6px' }} onClick={() => patch('builder_model')({ target: { value: m.id } })}>Builder</button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <datalist id="model-options">
                {models.map((m) => <option key={m.id} value={m.id} />)}
              </datalist>

              {testResult && (
                <div style={{ padding: 10, borderRadius: 8, border: `1px solid ${testResult.ok ? 'rgba(52,245,179,.4)' : 'rgba(255,93,108,.4)'}`, color: testResult.ok ? 'var(--ok)' : 'var(--danger)', fontSize: 13 }}>
                  {testResult.ok ? '✓ ' : '✗ '}{testResult.message}
                </div>
              )}
            </div>
            <div className="modal-foot">
              <button className="btn btn-ghost" onClick={save}>Back</button>
              <button className="btn btn-ghost" onClick={test} disabled={testing}>
                {testing ? <span className="spin" style={{ display: 'inline-block' }}>◌</span> : 'Test connection'}
              </button>
              <button className="btn btn-primary" onClick={save}>Save & close</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}