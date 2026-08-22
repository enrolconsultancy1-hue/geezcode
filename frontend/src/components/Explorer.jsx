import { useState } from 'react'
import { useStore } from '../store.jsx'
import { IconFolder, IconFile, IconChevron, IconPlus, IconTrash, IconX } from './icons.jsx'

function Node({ node, depth = 0, indent = 0 }) {
  const { openFile, activeFile, refreshTree, activeSlug } = useStore()
  const [open, setOpen] = useState(node.type === 'dir')
  const [adding, setAdding] = useState(false)

  const addEntry = async (e) => {
    e.stopPropagation()
    const name = prompt('Name (e.g. config.ts or folder-name):')
    if (!name || !activeSlug) return
    const type = name.includes('.') ? 'file' : 'dir'
    const path = node.path ? `${node.path}/${name}` : name
    await fetch(`/api/projects/${activeSlug}/entry`, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ path, type }),
    })
    refreshTree()
    setAdding(false)
  }

  const del = async (e) => {
    e.stopPropagation()
    if (!window.confirm(`Delete ${node.path}?`)) return
    if (!activeSlug) return
    await fetch(`/api/projects/${activeSlug}/delete`, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ path: node.path }),
    })
    refreshTree()
  }

  if (node.type === 'dir') {
    return (
      <div>
        <div className="tree-node" style={{ paddingLeft: 6 + indent }} onClick={() => setOpen(!open)}>
          <span className="chev"><IconChevron open={open} width={11} height={11} /></span>
          <IconFolder width={15} height={15} style={{ color: '#7aa2f7', flexShrink: 0 }} />
          <span className="nm">{node.name}</span>
          <span className="file-actions">
            <button title="New file/folder" onClick={addEntry}><IconPlus width={13} height={13} /></button>
            {node.path && <button title="Delete" onClick={del}><IconTrash width={13} height={13} /></button>}
          </span>
        </div>
        {open && (
          <div className="tree-children">
            {node.children?.map((c) => <Node key={c.path} node={c} indent={indent + 10} />)}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className={`tree-node ${activeFile === node.path ? 'active' : ''}`} style={{ paddingLeft: 6 + indent + 14 }}
      onClick={() => openFile(node.path)} title={node.path}
      onDoubleClick={() => openFile(node.path)}>
      <span className="chev" />
      <IconFile width={15} height={15} style={{ color: '#b8c4de', flexShrink: 0 }} />
      <span className="nm">{node.name}</span>
      <span className="file-actions">
        <button title="Delete" onClick={del}><IconTrash width={13} height={13} /></button>
      </span>
    </div>
  )
}

export default function Explorer() {
  const { tree, refreshTree, refreshProjects, activeSlug, setActiveSlug, project } = useStore()

  const newRoot = async () => {
    const name = prompt('Name (e.g. src or server.ts):')
    if (!name || !activeSlug) return
    const type = name.includes('.') ? 'file' : 'dir'
    await fetch(`/api/projects/${activeSlug}/entry`, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ path: name, type }),
    })
    refreshTree()
  }

  return (
    <aside className="explorer">
      <div className="er-head">
        {project?.name || 'Explorer'}
        <span className="spacer" />
        <button title="New file/folder" onClick={newRoot}><IconPlus width={15} height={15} /></button>
      </div>
      <div className="er-body">
        {tree.length === 0 ? (
          <div className="er-empty">
            No files yet.
            <br /><br />Run the <b>Build pipeline</b> from the activity bar to generate the full project from its blueprint.
          </div>
        ) : (
          tree.map((n) => <Node key={n.path} node={n} />)
        )}
      </div>
    </aside>
  )
}