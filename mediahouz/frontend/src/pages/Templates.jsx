import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listTemplates } from '../api/client'
import './Page.css'

export default function Templates() {
  const [templates, setTemplates] = useState([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    listTemplates().then(setTemplates).finally(() => setLoading(false))
  }, [])

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Templates</h1>
          <p className="page-sub">Ready-made skill sheets to get you started fast.</p>
        </div>
      </div>

      {loading ? (
        <div className="center-spinner"><div className="spinner" /></div>
      ) : (
        <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fill, minmax(260px, 1fr))', gap:16 }}>
          {templates.map(t => (
            <div key={t.template_id} className="card" style={{ padding:'22px 24px', cursor:'pointer' }}
              onClick={() => navigate('/app/create', { state: { template: t } })}>
              <div style={{ display:'flex', alignItems:'center', gap:12, marginBottom:12 }}>
                <span style={{ fontSize:28 }}>{t.emoji}</span>
                <div>
                  <div style={{ fontWeight:700, fontSize:15 }}>{t.name}</div>
                  <span className="badge badge-purple">{t.niche}</span>
                </div>
              </div>
              <p style={{ fontSize:13, color:'var(--fg-muted)', lineHeight:1.6 }}>{t.description}</p>
              {t.is_featured && <div className="badge badge-green" style={{ marginTop:12 }}>Featured</div>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
