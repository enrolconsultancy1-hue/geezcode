export function applyPipelineEvent(pipeline, ev) {
  if (ev.type === 'snapshot') return ev.detail || {}
  if (ev.type === 'progress') {
    return { ...pipeline, [ev.stage]: { status: ev.status, message: ev.message, detail: ev.detail } }
  }
  return pipeline
}

export function isPipelineOver(ev) {
  if (ev.type !== 'progress') return false
  if (ev.status === 'failed') return true
  return ev.stage === 'gate' && ev.status === 'passed'
}

export function appendActivityLog(log, ev) {
  if (ev.type !== 'activity') return log
  const entry = {
    id: `${ev.stage}-${ev.kind}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    stage: ev.stage,
    kind: ev.kind,
    message: ev.message || '',
    detail: ev.detail,
    at: new Date().toISOString(),
  }
  const stream = ev.detail?.stream
  // cmd_out + token entries are incremental — append to their parent stream entry
  if ((ev.kind === 'cmd_out' || ev.kind === 'token') && stream) {
    for (let i = log.length - 1; i >= 0; i--) {
      if (log[i].detail?.stream === stream) {
        const next = [...log]
        next[i] = { ...next[i], tail: (next[i].tail || '') + (entry.message || '') }
        return next
      }
    }
  }
  return [...log.slice(-499), entry]
}