import { useState } from 'react'
import { useStore } from '../store.jsx'
import { api } from '../api.js'
import { IconProject, IconArchitect, IconBuild, IconFlow, IconActivity, IconGear, IconUser, IconLogin, IconLogout } from './icons.jsx'
import LoginSignupModal from './LoginSignupModal.jsx'

export default function ActivityBar() {
  const { view, setView, activeSlug, project, startBuild, pipelineRunning, user, setSettingsOpen, isLoggedIn, refreshAuth } = useStore()
  const [profileOpen, setProfileOpen] = useState(false)
  const [loginOpen, setLoginOpen] = useState(false)
  const [signupOpen, setSignupOpen] = useState(false)

  const items = [
    { id: 'code', icon: IconProject, label: 'Explorer' },
    { id: 'architect', icon: IconArchitect, label: 'Architect' },
    { id: 'activity', icon: IconActivity, label: 'AI Activity' },
    { id: 'pipeline', icon: IconBuild, label: 'Pipeline' },
    { id: 'flow', icon: IconFlow, label: 'System' },
  ]
  const name = user?.display_name || user?.email?.split('@')[0] || ''

  const onLogout = async () => {
    await api.logout()
    await refreshAuth()
    setProfileOpen(false)
  }

  return (
    <nav className="activitybar">
      {items.map((it) => (
        <button key={it.id} className={view === it.id ? 'active' : ''} title={it.label} onClick={() => setView(it.id)}>
          <it.icon width={20} height={20} />
        </button>
      ))}
      <div className="spacer" />
      {activeSlug && project?.blueprint && (
        <button className={view === 'pipeline' ? 'active' : ''} title="Run production pipeline" onClick={() => startBuild(activeSlug)}>
          {pipelineRunning ? <span className="spin">◌</span> : <IconBuild width={20} height={20} />}
        </button>
      )}
      <div className="activitybar-bottom">
        <div className="profile-wrap">
          <button className="profile-btn" title={isLoggedIn ? (name || 'Account') : 'Sign in'} onClick={() => setProfileOpen((o) => !o)}>
            {isLoggedIn && user ? (
              user.avatar ? (
                <img src={user.avatar} alt={name} className="profile-avatar" />
              ) : (
                <span className="profile-initial">{(name || '?').slice(0, 1).toUpperCase()}</span>
              )
            ) : (
              <IconUser width={20} height={20} />
            )}
          </button>
          {profileOpen && (
            <>
              <div className="profile-back" onClick={() => setProfileOpen(false)} />
              <div className="profile-menu">
                {isLoggedIn && user ? (
                  <>
                    <div className="profile-head">
                      <span className="profile-avatar big">{user.avatar ? <img src={user.avatar} alt={name} /> : (name || '?').slice(0, 1).toUpperCase()}</span>
                      <div>
                        <div className="profile-name">{name || 'User'}</div>
                        <div className="profile-email">{user.email}</div>
                      </div>
                    </div>
                    <button className="menu-item" onClick={() => { setProfileOpen(false); setSettingsOpen(true) }}>
                      <IconGear width={15} height={15} /> Settings
                    </button>
                    <button className="menu-item danger" onClick={onLogout}>
                      <IconLogout width={15} height={15} /> Sign out
                    </button>
                  </>
                ) : (
                  <>
                    <div className="profile-head">
                      <span className="profile-avatar big"><IconUser width={18} height={18} /></span>
                      <div>
                        <div className="profile-name">Guest</div>
                        <div className="profile-email">Not signed in</div>
                      </div>
                    </div>
                    <button className="menu-item" onClick={() => { setProfileOpen(false); setLoginOpen(true) }}>
                      <IconLogin width={15} height={15} /> Sign in
                    </button>
                    <button className="menu-item" onClick={() => { setProfileOpen(false); setSignupOpen(true) }}>
                      <IconUser width={15} height={15} /> Create account
                    </button>
                  </>
                )}
              </div>
            </>
          )}
        </div>
        <button className={''} title="Settings" onClick={() => setSettingsOpen(true)}>
          <IconGear width={20} height={20} />
        </button>
        <span className="gmtxt">geezcodE v0.1</span>
      </div>
      <LoginSignupModal open={loginOpen} setOpen={setLoginOpen} mode="login" />
      <LoginSignupModal open={signupOpen} setOpen={setSignupOpen} mode="signup" />
    </nav>
  )
}