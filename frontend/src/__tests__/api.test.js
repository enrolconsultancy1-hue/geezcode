import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api.js'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('api client', () => {
  it('GETs settings and returns parsed json', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ profiles: [] }), { status: 200, headers: { 'content-type': 'application/json' } }),
    ))
    const out = await api.getSettings()
    expect(out.profiles).toEqual([])
    expect(fetch).toHaveBeenCalledWith('/api/settings', expect.objectContaining({ method: 'GET' }))
  })

  it('POSTs a body as JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'content-type': 'application/json' } }),
    ))
    await api.saveSettings({ active_profile: 'openrouter' })
    const [url, opts] = fetch.mock.calls[0]
    expect(url).toBe('/api/settings')
    expect(opts.method).toBe('POST')
    expect(JSON.parse(opts.body)).toEqual({ active_profile: 'openrouter' })
  })

  it('throws a readable error on non-2xx from the API', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Project not found' }), { status: 404, headers: { 'content-type': 'application/json' } }),
    ))
    await expect(api.getProject('nope')).rejects.toThrow('Project not found')
  })

  it('throws a generic error on network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.health()).rejects.toThrow('Request failed')
  })
})