import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../store/auth'
import { updateSettings } from '../api/client'
import './Page.css'

export default function Account() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [name, setName] = useState(user?.display_name || '')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  async function handleSave(e) {
    e.preventDefault()
    setBusy(true)
    await updateSettings({ display_name: name })
    setSaved(true)
    setBusy(false)
    setTimeout(() => setSaved(false), 2000)
  }

  function handleLogout() {
    logout()
    navigate('/')
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1 className="page-title">Account</h1>
      </div>

      <div style={{ display:'grid', gap:20, maxWidth:560 }}>
        {/* Profile */}
        <div className="card" style={{ padding:'24px 28px' }}>
          <div style={{ fontWeight:700, fontSize:16, marginBottom:20 }}>Profile</div>
          <form onSubmit={handleSave} style={{ display:'flex', flexDirection:'column', gap:14 }}>
            <label style={{ fontSize:13, fontWeight:600 }}>
              Display name
              <input style={{ marginTop:6, width:'100%' }} value={name} onChange={e => setName(e.target.value)} />
            </label>
            <label style={{ fontSize:13, fontWeight:600 }}>
              Email
              <input style={{ marginTop:6, width:'100%' }} value={user?.email || ''} disabled />
            </label>
            <button type="submit" className="btn btn-primary" style={{ alignSelf:'flex-start' }} disabled={busy}>
              {saved ? '✓ Saved' : busy ? <span className="spinner" style={{width:16,height:16}} /> : 'Save changes'}
            </button>
          </form>
        </div>

        {/* Plan */}
        <div className="card" style={{ padding:'24px 28px' }}>
          <div style={{ fontWeight:700, fontSize:16, marginBottom:4 }}>Plan & credits</div>
          <div style={{ color:'var(--fg-muted)', fontSize:13, marginBottom:16 }}>
            Manage your subscription and credit balance.
          </div>
          <div style={{ display:'flex', gap:16, flexWrap:'wrap' }}>
            <div style={{ flex:1, minWidth:120 }}>
              <div style={{ fontSize:12, color:'var(--fg-muted)', fontWeight:600, marginBottom:4 }}>Current plan</div>
              <div style={{ fontWeight:700, fontSize:18, textTransform:'capitalize' }}>{user?.plan || 'Starter'}</div>
            </div>
            <div style={{ flex:1, minWidth:120 }}>
              <div style={{ fontSize:12, color:'var(--fg-muted)', fontWeight:600, marginBottom:4 }}>Credits</div>
              <div style={{ fontWeight:700, fontSize:18, color:'var(--accent)' }}>{user?.credits ?? '—'}</div>
            </div>
          </div>
        </div>

        {/* Sign out */}
        <div className="card" style={{ padding:'24px 28px' }}>
          <div style={{ fontWeight:700, fontSize:16, marginBottom:4 }}>Sign out</div>
          <div style={{ color:'var(--fg-muted)', fontSize:13, marginBottom:16 }}>
            You'll need to sign back in to access your account.
          </div>
          <button className="btn btn-danger" style={{ fontSize:13, padding:'8px 18px' }} onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </div>
    </div>
  )
}
