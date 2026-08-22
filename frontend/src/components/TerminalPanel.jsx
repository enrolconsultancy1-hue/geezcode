import { useEffect, useRef, useState } from 'react'
import { Terminal } from 'xterm'
import { FitAddon } from '@xterm/addon-fit'
import { useStore } from '../store.jsx'
import 'xterm/css/xterm.css'
import { IconTerminal, IconX, IconChevron } from './icons.jsx'

export default function TerminalPanel() {
  const { activeSlug, cmdHistory, setTerminalOpen } = useStore()
  const containerRef = useRef(null)
  const termRef = useRef(null)
  const wsRef = useRef(null)
  const [open, setOpen] = useState(true)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!activeSlug || !open) return
    const container = containerRef.current
    if (!container) return

    const term = new Terminal({
      fontFamily: "'Cascadia Code', 'JetBrains Mono', Consolas, monospace",
      fontSize: 12.5, cursorBlink: true, theme: { background: '#0b0e14', foreground: '#e7ecf3' },
      scrollback: 4000,
    })
    const fit = new FitAddon()
    term.loadAddon(fit)
    term.open(container)
    termRef.current = term
    setReady(true)

    const ws = new WebSocket(`${location.origin.replace(/^http/, 'ws')}/ws/terminal/${activeSlug}`)
    wsRef.current = ws
    ws.onopen = () => {
      term.writeln('\x1b[1;32m⚡ geezcodE terminal\x1b[0m · workspace: ' + activeSlug)
      term.writeln('Type commands directly. Try: dir, npm run dev, git status')
      term.write('\x1b[1;32mPS\x1b[0m> ')
      fit.fit()
    }
    let buf = ''
    ws.onmessage = (e) => {
      const text = e.data
      const idx = text.lastIndexOf('\n')
      if (idx >= 0) {
        buf = text.slice(idx + 1)
        term.write(text.slice(0, idx + 1))
        term.write(buf)
      } else {
        buf += text
        term.write(text)
      }
    }
    ws.onclose = () => { term.writeln('\r\n\x1b[33mTerminal closed\x1b[0m') }

    let cmd = ''
    const onKey = (e) => {
      if (e.domEvent.key === 'Enter') {
        term.write('\r\n')
        if (cmd.trim() && ws.readyState === 1) {
          ws.send(cmd.trim() + '\n')
          cmd = ''
          // wait for server output; prompt is re-assumed by server echo
        } else {
          term.write('\x1b[1;32mPS\x1b[0m> ')
        }
      } else if (e.domEvent.key === 'Backspace') {
        if (cmd.length > 0) { cmd = cmd.slice(0, -1); term.write('\b \b') }
      } else if (e.domEvent.key === 'c' && e.domEvent.ctrlKey) {
        term.write('^C\r\n\x1b[1;32mPS\x1b[0m> ')
        cmd = ''
      } else if (!e.domEvent.ctrlKey && e.domEvent.key.length === 1) {
        cmd += e.domEvent.key
        term.write(e.domEvent.key)
      }
    }
    term.onKey(onKey)
    term.onData((d) => {
      // Handle paste handling — write raw data, append to cmd for simple cases
      if (d.length > 1) { cmd += d; term.write(d) }
    })
    const ro = new ResizeObserver(() => { try { fit.fit() } catch {} })
    ro.observe(container)

    return () => {
      ro.disconnect()
      try { ws.close() } catch {}
      try { term.dispose() } catch {}
    }
  }, [activeSlug, open])

  return (
    <div className="terminal-wrap">
      <div className="term-head">
        <IconTerminal width={13} height={13} /> Terminal
        <span className="spacer" />
        {cmdHistory.length > 0 && <span style={{ color: 'var(--warn)', textTransform: 'none', letterSpacing: 0 }}>{cmdHistory.length} runs</span>}
        <button className="iconbtn" onClick={() => setOpen(!open)} style={{ width: 24, height: 24 }}>
          <IconChevron open={open} width={12} height={12} />
        </button>
        <button className="iconbtn" onClick={() => setTerminalOpen(false)} style={{ width: 24, height: 24 }}><IconX width={12} height={12} /></button>
      </div>
      {open && <div ref={containerRef} className="term-body" style={{ height: '100%', minHeight: 0 }} />}
    </div>
  )
}