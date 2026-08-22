import { createContext, useCallback, useContext, useState } from 'react'
import { IconCheck, IconWarn, IconX } from './icons.jsx'

const ToastContext = createContext({ toasts: [], add: () => '', remove: () => {} })

export function useToast() {
  return useContext(ToastContext)
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const remove = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const add = useCallback(({ title, description, status = 'ok', duration = 3200 }) => {
    const id = Math.random().toString(36).slice(2, 9)
    setToasts((prev) => [...prev.slice(-4), { id, title, description, status }])
    setTimeout(() => remove(id), duration)
    return id
  }, [remove])

  return (
    <ToastContext.Provider value={{ toasts, add, remove }}>
      {children}
      <div className="toast-container">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.status}`} onClick={() => remove(t.id)}>
            <span className="toast-icon">
              {t.status === 'danger' ? <IconX width={15} height={15} /> : <IconCheck width={15} height={15} />}
            </span>
            <div className="toast-body">
              <div className="toast-title">{t.title}</div>
              {t.description && <div className="toast-desc">{t.description}</div>}
            </div>
            <button className="toast-close" onClick={(e) => { e.stopPropagation(); remove(t.id) }}>
              <IconX width={12} height={12} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}