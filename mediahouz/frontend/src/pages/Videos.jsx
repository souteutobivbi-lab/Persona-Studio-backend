import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listVideos, getVideoStatus, deleteVideo } from '../api/client'
import './Page.css'

const FILTERS = ['All', 'done', 'generating', 'pending', 'error']

export default function Videos() {
  const [videos, setVideos]   = useState([])
  const [filter, setFilter]   = useState('All')
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    listVideos().then(setVideos).finally(() => setLoading(false))
  }, [])

  // Poll in-progress videos
  useEffect(() => {
    const inProg = videos.filter(v => ['pending','generating'].includes(v.status))
    if (inProg.length === 0) return
    const id = setInterval(async () => {
      const updates = await Promise.all(inProg.map(v => getVideoStatus(v.video_id).catch(() => null)))
      updates.forEach(u => {
        if (!u) return
        setVideos(prev => prev.map(v => v.video_id === u.video_id ? { ...v, ...u } : v))
      })
    }, 3000)
    return () => clearInterval(id)
  }, [videos])

  async function handleDelete(id) {
    await deleteVideo(id)
    setVideos(prev => prev.filter(v => v.video_id !== id))
  }

  const filtered = filter === 'All' ? videos : videos.filter(v => v.status === filter)

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">My videos</h1>
          <p className="page-sub">{videos.length} video{videos.length !== 1 ? 's' : ''}</p>
        </div>
        <button className="btn btn-primary" onClick={() => navigate('/app/create')}>+ Create</button>
      </div>

      <div className="filter-row">
        {FILTERS.map(f => (
          <button key={f} className={['filter-chip', filter === f && 'active'].filter(Boolean).join(' ')} onClick={() => setFilter(f)}>
            {f.charAt(0).toUpperCase() + f.slice(1)}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="center-spinner"><div className="spinner" /></div>
      ) : filtered.length === 0 ? (
        <div className="empty-state card">
          <div className="empty-icon">▶</div>
          <div className="empty-title">No videos here</div>
          <div className="empty-sub">Create your first video to see it here.</div>
          <button className="btn btn-primary" onClick={() => navigate('/app/create')}>Create now</button>
        </div>
      ) : (
        <div className="video-grid">
          {filtered.map(v => (
            <VideoCard key={v.video_id} video={v} onDelete={() => handleDelete(v.video_id)} />
          ))}
        </div>
      )}
    </div>
  )
}

function VideoCard({ video, onDelete }) {
  const statusColor = {
    done:       '#16A34A',
    generating: '#D97706',
    pending:    '#6366F1',
    error:      '#DC2626',
  }[video.status] || '#6B7280'

  return (
    <div className="video-card card">
      <div className="video-thumb">
        {video.status === 'done' && video.output_path ? (
          <video
            src={video.output_path}
            controls
            playsInline
            style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: 8 }}
          />
        ) : (
          <>
            <span style={{ fontSize: 28, opacity: .3 }}>▶</span>
            {['pending','generating'].includes(video.status) && (
              <div className="video-progress-bar">
                <div className="video-progress-fill" style={{ width: `${video.progress}%` }} />
              </div>
            )}
          </>
        )}
      </div>
      <div className="video-info">
        <div className="video-title">{video.title}</div>
        <div className="video-meta" style={{ marginBottom: 8 }}>
          <span className="badge" style={{ background: statusColor + '22', color: statusColor }}>
            {video.status}
          </span>
          <span style={{ fontSize: 12, color: 'var(--fg-muted)' }}>
            {video.total_scenes} scenes
          </span>
        </div>
        {video.status === 'generating' && (
          <div style={{ fontSize: 12, color: 'var(--fg-muted)' }}>
            Scene {video.current_scene} / {video.total_scenes} · {video.progress}%
          </div>
        )}
        {video.status === 'error' && (
          <div style={{ fontSize: 12, color: '#DC2626' }}>{video.error}</div>
        )}
        {video.status === 'done' && video.output_path && (
          <a
            href={video.output_path}
            target="_blank"
            rel="noopener noreferrer"
            style={{ fontSize: 12, color: 'var(--accent)', textDecoration: 'none' }}
          >
            ↓ Download video
          </a>
        )}
        <button
          className="btn btn-danger"
          style={{ marginTop: 10, padding: '6px 12px', fontSize: 12 }}
          onClick={() => { if (confirm('Delete this video?')) onDelete() }}
        >
          Delete
        </button>
      </div>
    </div>
  )
}
