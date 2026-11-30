import { useEffect, useState } from 'react'
import { listScripts, deleteScript } from '../api/client'
import './Page.css'

export default function Scripts() {
  const [scripts, setScripts] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    listScripts().then(setScripts).finally(() => setLoading(false))
  }, [])

  async function handleDelete(id) {
    await deleteScript(id)
    setScripts(prev => prev.filter(s => s.script_id !== id))
  }

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Scripts</h1>
          <p className="page-sub">Saved and generated scripts</p>
        </div>
      </div>

      {loading ? (
        <div className="center-spinner"><div className="spinner" /></div>
      ) : scripts.length === 0 ? (
        <div className="empty-state card">
          <div className="empty-icon">✦</div>
          <div className="empty-title">No scripts yet</div>
          <div className="empty-sub">Generate a script from the Create flow to save it here.</div>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 16 }}>
          {scripts.map(s => (
            <div key={s.script_id} className="card" style={{ padding: '20px 24px' }}>
              <div style={{ display:'flex', justifyContent:'space-between', alignItems:'flex-start', gap:16 }}>
                <div>
                  <div style={{ fontWeight:700, fontSize:15, marginBottom:4 }}>{s.name}</div>
                  <div style={{ display:'flex', gap:8, alignItems:'center', flexWrap:'wrap' }}>
                    <span className="badge badge-purple">{s.niche}</span>
                    <span className="badge" style={{ background:'var(--bg-hover)', color:'var(--fg-muted)' }}>{s.mode}</span>
                    <span style={{ fontSize:12, color:'var(--fg-muted)' }}>
                      {JSON.parse(s.scenes_json || '[]').length} scenes
                    </span>
                  </div>
                </div>
                <button
                  className="btn btn-ghost"
                  style={{ fontSize:12, padding:'6px 12px', flexShrink:0 }}
                  onClick={() => { if (confirm('Delete this script?')) handleDelete(s.script_id) }}
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
