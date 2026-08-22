import { useState } from 'react'
import { IconChevron, IconSparkle } from './icons.jsx'

export default function AiThought({ text, label = 'model output', compact = false }) {
  const [open, setOpen] = useState(false)
  if (!text) return null
  const trimmed = (text || '').trim()
  const preview = trimmed.replace(/\s+/g, ' ').slice(0, 160)
  return (
    <div className={`aithought ${compact ? 'compact' : ''}`}>
      <button type="button" className="aithought-head" onClick={() => setOpen((o) => !o)}>
        <IconChevron open={open} width={13} height={13} />
        <IconSparkle width={13} height={13} />
        <span className="aithought-label">{label}</span>
        {!open && <span className="aithought-preview">{preview}{trimmed.length > 160 ? '...' : ''}</span>}
        <span className="aithought-toggle">{open ? 'collapse' : 'expand'}</span>
      </button>
      {open && <pre className="aithought-body">{text}</pre>}
    </div>
  )
}
