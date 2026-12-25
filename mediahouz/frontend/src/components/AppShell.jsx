import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../store/auth'
import { useApp }  from '../store/app'
import './AppShell.css'

const NAV = [
  { to: '/app',           label: 'Dashboard',      icon: '◈',  end: true },
  { to: '/app/videos',    label: 'My videos',       icon: '▶' },
  { to: '/app/scripts',   label: 'Scripts',         icon: '✦' },
  { to: '/app/personas',  label: 'Personas',        icon: '◎' },
  { to: '/app/templates', label: 'Templates',       icon: '⊞' },
  { to: '/app/styles',    label: 'Visual styles',   icon: '◈' },
  { to: '/app/voices',    label: 'Voices',          icon: '♪' },
  { to: '/app/create',    label: 'Create video',    icon: '+',  highlight: true },
]

export default function AppShell() {
  const { user, logout } = useAuth()
  const { toggleTheme, theme } = useApp()
  const navigate = useNavigate()

  function handleLogout() {
    logout()
    navigate('/')
  }

  const initials = user?.display_name
    ? user.display_name.split(' ').map(w => w[0]).join('').toUpperCase().slice(0,2)
    : (user?.email?.[0] || '?').toUpperCase()

  return (
    <div className="shell">
      {/* ── Sidebar ───────────────────────────────────────────────────── */}
      <aside className="sidebar">
        <div className="sidebar-logo">
          <span className="logo-mark">M</span>
          <span className="logo-name">MediaHouz</span>
        </div>

        <nav className="sidebar-nav">
          {NAV.map(({ to, label, icon, end, highlight }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                ['nav-item', isActive && 'active', highlight && 'nav-create'].filter(Boolean).join(' ')
              }
            >
              <span className="nav-icon">{icon}</span>
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button className="theme-btn" onClick={toggleTheme} title="Toggle theme">
            {theme === 'dark' ? '☀' : '☾'}
          </button>
          <NavLink to="/app/account" className="user-pill">
            <div className="avatar">{initials}</div>
            <div className="user-info">
              <span className="user-name">{user?.display_name || user?.email}</span>
              <span className="user-credits">{user?.credits ?? '—'} credits</span>
            </div>
          </NavLink>
        </div>
      </aside>

      {/* ── Main content ──────────────────────────────────────────────── */}
      <main className="shell-main">
        <Outlet />
      </main>
    </div>
  )
}
