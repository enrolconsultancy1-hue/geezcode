import { useState } from 'react'
import { useStore } from '../store.jsx'
import { api } from '../api.js'
import { IconX, IconSpinner } from './icons.jsx'

export default function LoginSignupModal({ open, setOpen, mode = 'login' }) {
  const { isLoggedIn, refreshAuth } = useStore()
  const [loggingIn, setLoggingIn] = useState(false)
  const [loginEmail, setLoginEmail] = useState('')
  const [loginPassword, setLoginPassword] = useState('')
  const [signupEmail, setSignupEmail] = useState('')
  const [signupPassword, setSignupPassword] = useState('')
  const [signupName, setSignupName] = useState('')

  if (!open || isLoggedIn) return null

  const close = () => setOpen(false)

  const doLogin = async (e) => {
    e.preventDefault()
    setLoggingIn(true)
    try {
      await api.login(loginEmail, loginPassword)
      await refreshAuth()
      close()
    } catch (err) {
      alert('Login failed: ' + (err.message || 'unknown error'))
    } finally {
      setLoggingIn(false)
    }
  }

  const doSignup = async (e) => {
    e.preventDefault()
    setLoggingIn(true)
    try {
      await api.signup(signupEmail, signupPassword, signupName)
      await refreshAuth()
      close()
    } catch (err) {
      alert('Signup failed: ' + (err.message || 'unknown error'))
    } finally {
      setLoggingIn(false)
    }
  }

  return (
    <div className="modal-back" onClick={close}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{mode === 'login' ? 'Login' : 'Signup'}</h2>
          <span className="spacer" />
          <button className="iconbtn" onClick={close}><IconX width={16} height={16} /></button>
        </div>

        {mode === 'login' ? (
          <form onSubmit={doLogin}>
            <div className="modal-body">
              <div className="sub" style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6 }}>
                Welcome back! Enter your credentials to access your account.
              </div>
              <div className="field">
                <label>Email</label>
                <input value={loginEmail} onChange={(e) => setLoginEmail(e.target.value)} placeholder="email@example.com" />
              </div>
              <div className="field">
                <label>Password</label>
                <input type="password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} placeholder="••••••••" />
              </div>
              {loggingIn && <p style={{ color: 'var(--muted)', fontSize: 12 }}>Logging in...</p>}
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-ghost" onClick={close}>Cancel</button>
              <button type="submit" className="btn btn-primary" disabled={loggingIn}>
                {loggingIn ? <IconSpinner width={14} height={14} /> : 'Login'}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={doSignup}>
            <div className="modal-body">
              <div className="sub" style={{ color: 'var(--muted)', fontSize: 13, lineHeight: 1.6 }}>
                Create an account to start building with AI.
              </div>
              <div className="field">
                <label>Name</label>
                <input value={signupName} onChange={(e) => setSignupName(e.target.value)} placeholder="Your Name" />
              </div>
              <div className="field">
                <label>Email</label>
                <input value={signupEmail} onChange={(e) => setSignupEmail(e.target.value)} placeholder="email@example.com" />
              </div>
              <div className="field">
                <label>Password</label>
                <input type="password" value={signupPassword} onChange={(e) => setSignupPassword(e.target.value)} placeholder="••••••••" />
              </div>
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-ghost" onClick={close}>Cancel</button>
              <button type="submit" className="btn btn-primary" disabled={loggingIn}>
                {loggingIn ? <IconSpinner width={14} height={14} /> : 'Signup'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}