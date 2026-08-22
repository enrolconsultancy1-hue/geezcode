import { describe, expect, it } from 'vitest'
import { applyPipelineEvent, isPipelineOver, appendActivityLog } from '../pipelineState.js'

describe('applyPipelineEvent', () => {
  it('applies progress events into the pipeline map', () => {
    const next = applyPipelineEvent({}, { type: 'progress', stage: 'builder', status: 'running', message: 'x', detail: null })
    expect(next.builder.status).toBe('running')
    expect(next.builder.message).toBe('x')
  })

  it('overwrites the same stage', () => {
    const one = applyPipelineEvent({}, { type: 'progress', stage: 'gate', status: 'running', message: 'waiting', detail: null })
    const two = applyPipelineEvent(one, { type: 'progress', stage: 'gate', status: 'passed', message: 'done', detail: {} })
    expect(two.gate.status).toBe('passed')
  })

  it('restores a full snapshot', () => {
    const next = applyPipelineEvent({ old: { status: 'running' } }, { type: 'snapshot', stage: '', status: '', detail: { gate: { status: 'passed' } } })
    expect(next).toEqual({ gate: { status: 'passed' } })
  })
})

describe('isPipelineOver', () => {
  it('is true when the gate passes', () => {
    expect(isPipelineOver({ type: 'progress', stage: 'gate', status: 'passed' })).toBe(true)
  })

  it('is true when any stage fails', () => {
    expect(isPipelineOver({ type: 'progress', stage: 'architect', status: 'failed' })).toBe(true)
  })

  it('is false while still running', () => {
    expect(isPipelineOver({ type: 'progress', stage: 'quality', status: 'running' })).toBe(false)
    expect(isPipelineOver({ type: 'ping' })).toBe(false)
    expect(isPipelineOver({ type: 'snapshot' })).toBe(false)
  })
})

describe('appendActivityLog', () => {
  it('appends non-stream activity entries', () => {
    const log = appendActivityLog([], { type: 'activity', stage: 'builder', kind: 'step', message: 'Building MS1…', detail: null })
    expect(log).toHaveLength(1)
    expect(log[0].kind).toBe('step')
    expect(log[0].stage).toBe('builder')
  })

  it('appends cmd_out lines onto the parent command stream', () => {
    let log = []
    log = appendActivityLog(log, { type: 'activity', stage: 'quality', kind: 'cmd', message: 'npm run lint', detail: { command: 'npm run lint', stream: 'cmd-quality-0' } })
    log = appendActivityLog(log, { type: 'activity', stage: 'quality', kind: 'cmd_out', message: 'ok', detail: { command: 'npm run lint', stream: 'cmd-quality-0' } })
    log = appendActivityLog(log, { type: 'activity', stage: 'quality', kind: 'cmd_out', message: 'clean', detail: { command: 'npm run lint', stream: 'cmd-quality-0' } })
    expect(log).toHaveLength(1)
    expect(log[0].tail).toBe('okclean')
  })

  it('keeps different streams separate', () => {
    let log = []
    log = appendActivityLog(log, { type: 'activity', stage: 'builder', kind: 'ai', message: 'Calling model', detail: { stream: 'token-builder-1' } })
    log = appendActivityLog(log, { type: 'activity', stage: 'builder', kind: 'token', message: 'tok1', detail: { stream: 'token-builder-1' } })
    log = appendActivityLog(log, { type: 'activity', stage: 'builder', kind: 'token', message: 'tok2', detail: { stream: 'token-builder-2' } })
    expect(log[0].tail).toBe('tok1')
    expect(log[1].message).toBe('tok2')
  })

  it('caps the log length', () => {
    let log = []
    for (let i = 0; i < 510; i++) {
      log = appendActivityLog(log, { type: 'activity', stage: 'docs', kind: 'step', message: `m${i}`, detail: null })
    }
    expect(log.length).toBeLessThanOrEqual(500)
  })
})