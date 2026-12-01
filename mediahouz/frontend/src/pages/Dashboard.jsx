import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../store/auth'
import { listVideos, listPersonas } from '../api/client'
import './Page.css'

export default function Dashboard() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [videos, setVideos]   = useState([])
  const [personas, setPersonas] = useState([])
  const [loading, setLoading]  = useState(true)

  useEffect(() => {
    Promise.all([listVideos(), listPersonas()])
      .then(([v, p]) => { setVideos(v); setPersonas(p) })
      .finally(() => setLoading(false))
  }, [])

  const recent = videos.slice(0, 4)
  const done   = videos.filter(v => v.status === 'done').length
  const inProgress = videos.filter(v => ['pending','generating'].includes(v.status)).length

  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'

  return (
    <div className="page">
      {/* ── Header ──────────────────────────────────────────────────── */}
      <div className="page-header">
        <div>
          <h1 className="page-title">{greeting}, {user?.display_name?.split(' ')[0] || 'there'} 👋</h1>
          <p className="page-sub">Here's what's happening with your content.</p>
        </div>
        <button className="btn btn-primary" onClick={() => navigate('/app/create')}>
          + Create video
        </button>
      </div>

      {/* ── Stats ───────────────────────────────────────────────────── */}
      <div className="stats-grid">
        <div className="stat-tile card">
          <div className="stat-label">Credits remaining</div>
          <div className="stat-value accent">{user?.credits ?? '—'}</div>
        </div>
        <div className="stat-tile card">
          <div className="stat-label">Videos created</div>
          <div className="stat-value">{done}</div>
        </div>
        <div className="stat-tile card">
          <div className="stat-label">In progress</div>
          <div className="stat-value">{inProgress}</div>
        </div>
        <div className="stat-tile card">
          <div className="stat-label">Personas</div>
          <div className="stat-value">{personas.length}</div>
        </div>
      </div>

      {/* ── Recent videos ───────────────────────────────────────────── */}
      <section className="page-section">
        <div className="section-hd">
          <h2 className="section-ttl">Recent videos</h2>
          <button className="btn btn-ghost" style={{ fontSize: 13 }} onClick={() => navigate('/app/videos')}>
            View all →
          </button>
        </div>

        {loading ? (
          <div className="center-spinner"><div className="spinner" /></div>
        ) : recent.length === 0 ? (
          <div className="empty-state card">
            <div className="empty-icon">▶</div>
            <div className="empty-title">No videos yet</div>
            <div className="empty-sub">Create your first video to see it here.</div>
            <button className="btn btn-primary" onClick={() => navigate('/app/create')}>Create now</button>
          </div>
        ) : (
          <div className="video-grid">
            {recent.map(v => <VideoCard key={v.video_id} video={v} />)}
          </div>
        )}
      </section>

      {/* ── Personas quick-access ───────────────────────────────────── */}
      {personas.length > 0 && (
        <section className="page-section">
          <div className="section-hd">
            <h2 className="section-ttl">Your personas</h2>
            <button className="btn btn-ghost" style={{ fontSize: 13 }} onClick={() => navigate('/app/personas')}>
              Manage →
            </button>
          </div>
          <div className="persona-row">
            {personas.slice(0,4).map(p => (
              <div key={p.persona_id} className="persona-chip card">
                <div className="p-avatar" style={{ background: p.avatar_color }}>{p.name[0]}</div>
                <div>
                  <div className="p-name">{p.name}</div>
                  <div className="p-niche">{p.niche}</div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

function VideoCard({ video }) {
  const statusColor = {
    done:       '#16A34A',
    generating: '#D97706',
    pending:    '#6366F1',
    error:      '#DC2626',
  }[video.status] || '#6B7280'

  return (
    <div className="video-card card">
      <div className="video-thumb" style={{ background: 'linear-gradient(135deg,#1e2038,#0a0b15)' }}>
        <span style={{ fontSize: 28 }}>▶</span>
        {video.status !== 'done' && (
          <div className="video-progress-bar">
            <div className="video-progress-fill" style={{ width: `${video.progress}%` }} />
          </div>
        )}
      </div>
      <div className="video-info">
        <div className="video-title">{video.title}</div>
        <div className="video-meta">
          <span className="badge" style={{ background: statusColor + '22', color: statusColor }}>
            {video.status}
          </span>
          <span style={{ fontSize: 12, color: 'var(--fg-muted)' }}>
            {video.total_scenes} scenes · {video.model}
          </span>
        </div>
      </div>
    </div>
  )
}
