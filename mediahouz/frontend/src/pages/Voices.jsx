import { useEffect, useRef, useState } from 'react'
import { listVoices, cloneVoice, generateTTS, getVoiceStatus, deleteVoice, listPersonas } from '../api/client'
import './Page.css'

const MAX_TEST_CHARS = 600

export default function Voices() {
  const [voices, setVoices]     = useState([])
  const [loading, setLoading]   = useState(true)
  const [status, setStatus]     = useState(null)
  const [tab, setTab]           = useState('mine')        // 'mine' | 'all'
  const [query, setQuery]       = useState('')
  const [playing, setPlaying]   = useState('')            // voice_id being previewed
  const [notice, setNotice]     = useState('')
  const [copied, setCopied]     = useState('')
  const [deleting, setDeleting]   = useState('')
  const audioRef = useRef(null)

  // voiceover test
  const [selected, setSelected] = useState(null)
  const [text, setText]         = useState('')
  const [making, setMaking]     = useState(false)
  const [audioUrl, setAudioUrl] = useState('')
  const [testError, setTestError] = useState('')

  // clone
  const [cloneName, setCloneName]   = useState('')
  const [cloneDesc, setCloneDesc]   = useState('')
  const [cloneFiles, setCloneFiles] = useState([])
  const [cloning, setCloning]       = useState(false)
  const [cloneMsg, setCloneMsg]     = useState('')

  async function load() {
    setLoading(true)
    try {
      const [v, s] = await Promise.all([listVoices(), getVoiceStatus().catch(() => null)])
      setVoices(Array.isArray(v) ? v : [])
      setStatus(s)
      const mine = (Array.isArray(v) ? v : []).some(isMine)
      setTab(mine ? 'mine' : 'all')
    } catch (e) {
      setNotice(`Could not load voices: ${e.message}`)
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [])
  useEffect(() => () => { if (audioRef.current) audioRef.current.pause() }, [])

  function isMine(v) { return v.category && !['premade', 'shared'].includes(v.category) }

  async function preview(v) {
    setNotice('')
    if (audioRef.current) { audioRef.current.pause(); audioRef.current = null }
    if (playing === v.voice_id) { setPlaying(''); return }
    setPlaying('loading')
    try {
      const res = await fetch(`/api/personas/voices/${v.voice_id}/sample`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('mh_token') || ''}` },
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || `HTTP ${res.status}`)
      }
      const url = URL.createObjectURL(await res.blob())
      const audio = new Audio(url)
      audioRef.current = audio
      setPlaying(v.voice_id)
      audio.onended = () => { setPlaying(''); URL.revokeObjectURL(url); audioRef.current = null }
      await audio.play()
    } catch (e) {
      setPlaying('')
      setNotice(`Preview failed: ${e.message}`)
    }
  }

  async function makeVoiceover() {
    if (!selected || !text.trim()) return
    setMaking(true); setTestError('')
    if (audioUrl) URL.revokeObjectURL(audioUrl)
    setAudioUrl('')
    try {
      const blob = await generateTTS(selected.voice_id, text.trim())
      setAudioUrl(URL.createObjectURL(blob))
    } catch (e) {
      setTestError(e.message)
    } finally {
      setMaking(false)
    }
  }

  async function doClone() {
    if (!cloneName.trim() || !cloneFiles.length) return
    setCloning(true); setCloneMsg('')
    try {
      const v = await cloneVoice(cloneName.trim(), cloneDesc.trim(), cloneFiles)
      setVoices(prev => [v, ...prev.filter(x => x.voice_id !== v.voice_id)])
      setTab('mine')
      setCloneName(''); setCloneDesc(''); setCloneFiles([])
      setCloneMsg(`Cloned "${v.name}". It is now in My voices.`)
    } catch (e) {
      setCloneMsg(`Clone failed: ${e.message}`)
    } finally {
      setCloning(false)
    }
  }

  function canDelete(v) { return ['cloned', 'generated'].includes(v.category) }

  async function removeVoice(v) {
    setNotice('')
    let usedBy = []
    try {
      const ps = await listPersonas()
      usedBy = (Array.isArray(ps) ? ps : []).filter(p => p.elevenlabs_voice_id === v.voice_id).map(p => p.name)
    } catch {}
    const warn = usedBy.length
      ? `\n\nThis voice is set on: ${usedBy.join(', ')}. Their voice will be cleared.`
      : ''
    if (!window.confirm(`Delete the cloned voice "${v.name}" from ElevenLabs? This cannot be undone.${warn}`)) return
    setDeleting(v.voice_id)
    try {
      await deleteVoice(v.voice_id)
      setVoices(prev => prev.filter(x => x.voice_id !== v.voice_id))
      if (selected?.voice_id === v.voice_id) { setSelected(null); setAudioUrl('') }
      setCloneMsg(`Deleted "${v.name}".`)
    } catch (e) {
      setNotice(`Delete failed: ${e.message}`)
    } finally {
      setDeleting('')
    }
  }

  function copyId(id) {
    try { navigator.clipboard.writeText(id) } catch {}
    setCopied(id)
    setTimeout(() => setCopied(''), 1500)
  }

  const q = query.trim().toLowerCase()
  const shown = voices
    .filter(v => tab === 'all' || isMine(v))
    .filter(v => !q || `${v.name} ${v.accent} ${v.gender} ${v.description}`.toLowerCase().includes(q))
  const mineCount = voices.filter(isMine).length

  const pill = (id, label) => (
    <button key={id} className={`btn ${tab === id ? 'btn-primary' : 'btn-ghost'}`}
            style={{ padding: '6px 14px', fontSize: 13 }} onClick={() => setTab(id)}>{label}</button>
  )

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Voices</h1>
          <p className="page-sub">Your ElevenLabs voices: preview them, test a voiceover and clone a new one.</p>
        </div>
      </div>

      {status && !status.can_list && (
        <div className="card" style={{ padding: '14px 18px', marginBottom: 20, borderLeft: '4px solid #EF4444' }}>
          <div style={{ fontWeight: 700, marginBottom: 4 }}>Your own voices can't be listed</div>
          <div style={{ fontSize: 13, color: 'var(--fg-muted)', lineHeight: 1.5 }}>
            {status.message || 'The ElevenLabs key was rejected.'} In ElevenLabs, open Developers, then API Keys,
            and turn on Voices: Read and Text to Speech for the key the server uses. Until then only the shared library shows.
          </div>
        </div>
      )}

      {notice && <div style={{ marginBottom: 16, fontSize: 13, color: '#EF4444' }}>{notice}</div>}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 20, marginBottom: 32 }}>
        {/* Voiceover test */}
        <div className="card" style={{ padding: 20 }}>
          <div style={{ fontWeight: 700, fontSize: 16, marginBottom: 4 }}>Test a voiceover</div>
          <div style={{ fontSize: 13, color: 'var(--fg-muted)', marginBottom: 12 }}>
            {selected ? <>Voice: <b>{selected.name}</b></> : 'Pick a voice below with "Use for test".'} Each test uses ElevenLabs credits.
          </div>
          <textarea rows={4} maxLength={MAX_TEST_CHARS} placeholder="Type the line you want to hear"
                    value={text} onChange={e => setText(e.target.value)} />
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 10, flexWrap: 'wrap' }}>
            <button className="btn btn-primary" disabled={!selected || !text.trim() || making} onClick={makeVoiceover}>
              {making ? 'Generating…' : 'Generate voiceover'}
            </button>
            <span style={{ fontSize: 12, color: 'var(--fg-muted)' }}>{text.length}/{MAX_TEST_CHARS}</span>
          </div>
          {testError && <div style={{ marginTop: 10, fontSize: 13, color: '#EF4444' }}>{testError}</div>}
          {audioUrl && (
            <div style={{ marginTop: 14 }}>
              <audio controls src={audioUrl} style={{ width: '100%' }} />
              <a className="btn btn-ghost" style={{ marginTop: 8, display: 'inline-block', fontSize: 13 }}
                 href={audioUrl} download={`voiceover-${(selected?.name || 'voice').replace(/\s+/g, '-')}.mp3`}>Download MP3</a>
            </div>
          )}
        </div>

        {/* Clone */}
        <div className="card" style={{ padding: 20 }}>
          <div style={{ fontWeight: 700, fontSize: 16, marginBottom: 4 }}>Clone a voice</div>
          <div style={{ fontSize: 13, color: 'var(--fg-muted)', marginBottom: 12 }}>
            Upload 1 to 5 clean recordings (MP3 or WAV, 30 seconds to 3 minutes each) of one speaker, with no music or background noise.
            Only clone a voice you own or have permission to use.
          </div>
          <input placeholder="Voice name" value={cloneName} onChange={e => setCloneName(e.target.value)} style={{ marginBottom: 8 }} />
          <input placeholder="Description (optional)" value={cloneDesc} onChange={e => setCloneDesc(e.target.value)} style={{ marginBottom: 8 }} />
          <input type="file" accept="audio/*" multiple onChange={e => setCloneFiles(Array.from(e.target.files || []).slice(0, 5))} />
          <div style={{ marginTop: 10 }}>
            <button className="btn btn-primary" disabled={!cloneName.trim() || !cloneFiles.length || cloning} onClick={doClone}>
              {cloning ? 'Cloning…' : `Clone voice${cloneFiles.length ? ` (${cloneFiles.length} file${cloneFiles.length > 1 ? 's' : ''})` : ''}`}
            </button>
          </div>
          {cloneMsg && <div style={{ marginTop: 10, fontSize: 13, color: cloneMsg.startsWith('Clone failed') ? '#EF4444' : 'var(--fg-muted)' }}>{cloneMsg}</div>}
        </div>
      </div>

      {/* Voice list */}
      <div className="section-hd">
        <div className="section-ttl">Voices</div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          {pill('mine', `My voices (${mineCount})`)}
          {pill('all', `All (${voices.length})`)}
          <input placeholder="Search" value={query} onChange={e => setQuery(e.target.value)} style={{ width: 160 }} />
        </div>
      </div>

      {loading ? (
        <div style={{ color: 'var(--fg-muted)', fontSize: 14 }}>Loading voices…</div>
      ) : shown.length === 0 ? (
        <div className="card" style={{ padding: 24, fontSize: 14, color: 'var(--fg-muted)' }}>
          {tab === 'mine'
            ? 'No cloned voices found on this ElevenLabs account yet. Clone one above, or switch to All.'
            : 'No voices match your search.'}
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 14 }}>
          {shown.map(v => (
            <div key={v.voice_id} className="card"
                 style={{ padding: 16, outline: selected?.voice_id === v.voice_id ? '2px solid var(--accent)' : 'none' }}>
              <div style={{ fontWeight: 700, fontSize: 15 }}>
                {v.name}
                {isMine(v) && <span style={{ fontSize: 11, background: 'var(--accent)', color: '#fff', padding: '1px 7px', borderRadius: 100, marginLeft: 8 }}>{v.category}</span>}
              </div>
              <div style={{ fontSize: 12, color: 'var(--fg-muted)', margin: '4px 0 12px', minHeight: 18 }}>
                {[v.gender, v.accent].filter(Boolean).join(' · ') || v.description || '\u00A0'}
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: 13 }} onClick={() => preview(v)}>
                  {playing === v.voice_id ? 'Stop' : 'Preview'}
                </button>
                <button className="btn btn-outline" style={{ padding: '6px 12px', fontSize: 13 }} onClick={() => setSelected(v)}>
                  {selected?.voice_id === v.voice_id ? 'Selected' : 'Use for test'}
                </button>
                <button className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: 13 }} onClick={() => copyId(v.voice_id)}>
                  {copied === v.voice_id ? 'Copied' : 'Copy ID'}
                </button>
                {canDelete(v) && (
                  <button className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: 13, color: '#EF4444' }}
                          disabled={deleting === v.voice_id} onClick={() => removeVoice(v)}>
                    {deleting === v.voice_id ? 'Deleting…' : 'Delete'}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
