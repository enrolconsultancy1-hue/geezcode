const API = '/api'

async function req(method, path, body) {
  let res
  try {
    res = await fetch(API + path, {
      method,
      headers: { 'content-type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('Request failed: cannot reach the geezcodE server')
  }
  const json = await res.json().catch(() => ({ ok: false, message: 'Invalid response' }))
  if (!res.ok && json.ok === undefined) {
    const msg = json.message || (typeof json.detail === 'string' ? json.detail : '') || `Request failed (${res.status})`
    throw new Error(msg)
  }
  return json
}

export const api = {
  health: () => req('GET', '/health'),
  getSettings: () => req('GET', '/settings'),
  saveSettings: (s) => req('POST', '/settings', s),
  testProvider: (p) => req('POST', '/settings/test', p),
  listProviderModels: (p) => req('POST', '/settings/models', p),

  listProjects: () => req('GET', '/projects'),
  createProject: (payload) => req('POST', '/projects', payload),
  getProject: (slug) => req('GET', `/projects/${slug}`),
  updateIdea: (slug, idea) => req('POST', `/projects/${slug}/idea`, idea),
  deleteProject: (slug) => req('DELETE', `/projects/${slug}`),

  runArchitect: (slug, background = false) => req('POST', `/projects/${slug}/architect`, background ? { background: true } : undefined),
  getBlueprint: (slug) => req('GET', `/projects/${slug}/blueprint`),
  updateBlueprint: (slug, blueprint) => req('PUT', `/projects/${slug}/blueprint`, blueprint),
  startBuild: (slug, profile_id) => req('POST', `/projects/${slug}/build`, { profile_id }),
  getPlan: (slug) => req('GET', `/projects/${slug}/plan`),
  exportProject: (slug) => req('GET', `/projects/${slug}/export`),
  importProject: (payload) => req('POST', '/projects/import', payload),

  tree: (slug) => req('GET', `/projects/${slug}/tree`),
  readFile: (slug, path) => req('GET', `/projects/${slug}/file?path=${encodeURIComponent(path)}`),
  writeFile: (slug, path, content) => req('PUT', `/projects/${slug}/file`, { path, content }),
  createEntry: (slug, path, type) => req('POST', `/projects/${slug}/entry`, { path, type }),
  deleteEntry: (slug, path) => req('POST', `/projects/${slug}/delete`, { path }),
  run: (slug, command) => req('POST', `/projects/${slug}/run`, { command }),

  pipelineSocket: (slug) => new WebSocket(`${location.origin.replace(/^http/, 'ws')}/ws/pipeline/${slug}`),
  terminalSocket: (slug) => new WebSocket(`${location.origin.replace(/^http/, 'ws')}/ws/terminal/${slug}`),

  signup: (email, password, display_name) => req('POST', '/auth/signup', { email, password, display_name }),
  login: (email, password) => req('POST', '/auth/login', { email, password }),
  logout: () => req('POST', '/auth/logout'),
  me: () => req('GET', '/auth/me'),
}