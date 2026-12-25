import { useEffect, useRef, useState } from 'react'
import { listVoices, cloneVoice, generateTTS, getVoiceStatus, deleteVoice, listPersonas, cleanAudio } from '../api/client'
import './Page.css'

const MAX_CHARS = 5000
const MODELS = [
  { id: 'eleven_turbo_v2',        label: 'Fast (Turbo v2)' },
  { id: 'eleven_multilingual_v2', label: 'High quality (Multilingual v2)' },
]
const MAX_CLEAN_SECONDS = 600
const fileDuration = (file) => new Promise(resolve => {
  const url = URL.createObjectURL(file)
  const a = new Audio(url)
  a.onloadedmetadata = () => { URL.revokeObjectURL(url); resolve(isFinite(a.duration) ? a.duration : 0) }
  a.onerror = () => { URL.revokeObjectURL(url); resolve(0) }
})
const credits = (sec) => Math.ceil((sec || 0) / 60 * 1000).toLocaleString()
const slug = (t) => (t || 'voice').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'voice'
const fmtDur = (sec) => (sec && isFinite(sec)) ? `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}` : '–'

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

  // voiceover studio
  const [voiceId, setVoiceId]     = useState('')
  const [voiceFilter, setVoiceFilter] = useState('')
  const [text, setText]           = useState('')
  const [model, setModel]         = useState(MODELS[0].id)
  const [stability, setStability] = useState(0.5)
  const [similarity, setSimilarity] = useState(0.75)
  const [speed, setSpeed]         = useState(1.0)
  const [making, setMaking]       = useState(false)
  const [takes, setTakes]         = useState([])
  const [testError, setTestError] = useState('')

  // clone
  const [cloneName, setCloneName]   = useState('')
  const [cloneDesc, setCloneDesc]   = useState('')
  const [cloneFiles, setCloneFiles] = useState([])
  const [cloning, setCloning]       = useState(false)
  const [cloneMsg, setCloneMsg]     = useState('')
  const [cloneClean, setCloneClean] = useState(false)
  const [cloneSecs, setCloneSecs]   = useState(0)

  // clean audio tool
  const [cleanFile, setCleanFile]   = useState(null)
  const [cleanSecs, setCleanSecs]   = useState(0)
  const [cleanMode, setCleanMode]   = useState('quick')   // 'quick' (free) | 'studio' (ElevenLabs)
  const [cleaning, setCleaning]     = useState(false)
  const [cleanMsg, setCleanMsg]     = useState('')
  const [cleanOut, setCleanOut]     = useState(null)      // { url, file }

  async function load() {
    setLoading(true)
    try {
      const [v, s] = await Promise.all([listVoices(), getVoiceStatus().catch(() => null)])
      setVoices(Array.isArray(v) ? v : [])
      setStatus(s)
      const mine = (Array.isArray(v) ? v : []).some(isMine)
      setTab(mine ? 'mine' : 'all')
      const list = Array.isArray(v) ? v : []
      setVoiceId(cur => cur || (list.find(isMine) || list[0] || {}).voice_id || '')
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

  const selected = voices.find(v => v.voice_id === voiceId) || null

  async function makeVoiceover() {
    if (!selected || !text.trim() || making) return
    setMaking(true); setTestError('')
    try {
      const blob = await generateTTS(selected.voice_id, text.trim(), {
        model_id: model, stability, similarity_boost: similarity, speed,
      })
      const url = URL.createObjectURL(blob)
      const take = { id: Date.now(), url, voiceName: selected.name, text: text.trim(), model, duration: 0,
                     file: `${slug(selected.name)}-${new Date().toTimeString().slice(0, 8).replace(/:/g, '')}.mp3` }
      const probe = new Audio(url)
      probe.onloadedmetadata = () => setTakes(prev => prev.map(t => t.id === take.id ? { ...t, duration: probe.duration } : t))
      setTakes(prev => [take, ...prev].slice(0, 10))
    } catch (e) {
      setTestError(e.message)
    } finally {
      setMaking(false)
    }
  }

  function removeTake(id) {
    setTakes(prev => {
      const t = prev.find(x => x.id === id)
      if (t) URL.revokeObjectURL(t.url)
      return prev.filter(x => x.id !== id)
    })
  }

  async function doClone() {
    if (!cloneName.trim() || !cloneFiles.length) return
    setCloning(true); setCloneMsg('')
    try {
      const v = await cloneVoice(cloneName.trim(), cloneDesc.trim(), cloneFiles, cloneClean)
      setVoices(prev => [v, ...prev.filter(x => x.voice_id !== v.voice_id)])
      setTab('mine')
      setCloneName(''); setCloneDesc(''); setCloneFiles([]); setCloneSecs(0)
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
      if (voiceId === v.voice_id) setVoiceId('')
      setCloneMsg(`Deleted "${v.name}".`)
    } catch (e) {
      setNotice(`Delete failed: ${e.message}`)
    } finally {
      setDeleting('')
    }
  }

  async function onCloneFiles(list) {
    const files = Array.from(list || []).slice(0, 5)
    setCloneFiles(files)
    const secs = await Promise.all(files.map(fileDuration))
    setCloneSecs(secs.reduce((a, b) => a + b, 0))
  }

  async function onCleanFile(f) {
    setCleanFile(f || null); setCleanMsg('')
    if (cleanOut) { URL.revokeObjectURL(cleanOut.url); setCleanOut(null) }
    setCleanSecs(f ? await fileDuration(f) : 0)
  }

  async function runClean() {
    if (!cleanFile || cleaning) return
    setCleaning(true); setCleanMsg('')
    if (cleanOut) { URL.revokeObjectURL(cleanOut.url); setCleanOut(null) }
    try {
      const blob = await cleanAudio(cleanFile, cleanMode)
      setCleanOut({ url: URL.createObjectURL(blob), file: `${slug(cleanFile.name.replace(/\.[^.]+$/, ''))}-clean.mp3` })
    } catch (e) {
      setCleanMsg(e.message)
    } finally {
      setCleaning(false)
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

      <div className="card" style={{ padding: 22, marginBottom: 24, minWidth: 0, boxSizing: 'border-box', maxWidth: '100%' }}>
        <div style={{ fontWeight: 700, fontSize: 17, marginBottom: 4 }}>Voiceover studio</div>
        <div style={{ fontSize: 13, color: 'var(--fg-muted)', marginBottom: 16 }}>
          Write or paste your script, pick a voice, generate and download the MP3. Every take counts against your ElevenLabs credits.
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(300px, 100%), 1fr))', gap: 22 }}>
          <div style={{ minWidth: 0 }}>
            <label style={{ fontSize: 13, fontWeight: 600 }}>Script</label>
            <textarea rows={11} maxLength={MAX_CHARS} placeholder="Paste or type the voiceover script"
                      value={text} onChange={e => setText(e.target.value)}
                      style={{ width: '100%', boxSizing: 'border-box', marginTop: 6, resize: 'vertical' }} />
            <div style={{ fontSize: 12, color: 'var(--fg-muted)', marginTop: 6 }}>
              {text.length}/{MAX_CHARS} characters · {text.trim() ? text.trim().split(/\s+/).length : 0} words · about {fmtDur((text.trim() ? text.trim().split(/\s+/).length : 0) / 2.6 / speed)} spoken (estimate)
            </div>
          </div>

          <div style={{ minWidth: 0 }}>
            <label style={{ fontSize: 13, fontWeight: 600 }}>Voice</label>
            <input placeholder="Search voices" value={voiceFilter} onChange={e => setVoiceFilter(e.target.value)}
                   style={{ width: '100%', boxSizing: 'border-box', margin: '6px 0' }} />
            <select value={voiceId} onChange={e => setVoiceId(e.target.value)} style={{ width: '100%', boxSizing: 'border-box' }}>
              {!voiceId && <option value="">Choose a voice</option>}
              {(() => {
                const f = voiceFilter.trim().toLowerCase()
                const ok = v => !f || `${v.name} ${v.accent} ${v.gender}`.toLowerCase().includes(f) || v.voice_id === voiceId
                const mine = voices.filter(v => isMine(v) && ok(v))
                const lib  = voices.filter(v => !isMine(v) && ok(v))
                const opt  = v => <option key={v.voice_id} value={v.voice_id}>{v.name}{[v.gender, v.accent].filter(Boolean).length ? ` (${[v.gender, v.accent].filter(Boolean).join(', ')})` : ''}</option>
                return [
                  mine.length > 0 && <optgroup key="m" label="My voices">{mine.map(opt)}</optgroup>,
                  lib.length  > 0 && <optgroup key="l" label="Library">{lib.map(opt)}</optgroup>,
                ]
              })()}
            </select>
            <div style={{ display: 'flex', gap: 8, margin: '8px 0 14px', flexWrap: 'wrap' }}>
              <button className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: 13 }} disabled={!selected} onClick={() => selected && preview(selected)}>
                {selected && playing === selected.voice_id ? 'Stop preview' : 'Preview voice'}
              </button>
            </div>

            <label style={{ fontSize: 13, fontWeight: 600 }}>Model</label>
            <select value={model} onChange={e => setModel(e.target.value)} style={{ width: '100%', boxSizing: 'border-box', margin: '6px 0 14px' }}>
              {MODELS.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
            </select>

            {[
              ['Stability', stability, setStability, 0, 1, 0.05, 'Lower is more expressive, higher is steadier'],
              ['Similarity', similarity, setSimilarity, 0, 1, 0.05, 'Higher sticks closer to the original voice'],
              ['Speed', speed, setSpeed, 0.7, 1.2, 0.05, '1.0 is normal pace'],
            ].map(([label, val, set, min, max, step, hint]) => (
              <div key={label} style={{ marginBottom: 10 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
                  <span style={{ fontWeight: 600 }}>{label}</span><span>{Number(val).toFixed(2)}</span>
                </div>
                <input type="range" min={min} max={max} step={step} value={val}
                       onChange={e => set(parseFloat(e.target.value))} style={{ width: '100%' }} />
                <div style={{ fontSize: 11, color: 'var(--fg-muted)' }}>{hint}</div>
              </div>
            ))}
            <button className="btn btn-outline" style={{ padding: '4px 10px', fontSize: 12 }}
                    onClick={() => { setStability(0.5); setSimilarity(0.75); setSpeed(1.0) }}>Reset settings</button>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginTop: 18, flexWrap: 'wrap' }}>
          <button className="btn btn-primary" disabled={!selected || !text.trim() || making} onClick={makeVoiceover}>
            {making ? 'Generating…' : 'Generate voiceover'}
          </button>
          {!selected && <span style={{ fontSize: 13, color: 'var(--fg-muted)' }}>Choose a voice first.</span>}
        </div>
        {testError && <div style={{ marginTop: 12, fontSize: 13, color: '#EF4444', wordBreak: 'break-word' }}>{testError}</div>}

        {takes.length > 0 && (
          <div style={{ marginTop: 22, minWidth: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 10, flexWrap: 'wrap', marginBottom: 4 }}>
              <div style={{ fontWeight: 700, fontSize: 15 }}>Your takes ({takes.length})</div>
              <button className="btn btn-ghost" style={{ padding: '4px 10px', fontSize: 12, color: '#EF4444' }}
                      onClick={() => { if (window.confirm('Remove all takes from this page? Downloaded files are not affected.')) takes.slice().forEach(t => removeTake(t.id)) }}>
                Clear all
              </button>
            </div>
            <div style={{ fontSize: 12, color: 'var(--fg-muted)', marginBottom: 10 }}>
              Kept until you leave or refresh this page, so download the ones you want.
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: 12 }}>
              {takes.map(t => (
                <div key={t.id} className="card" style={{ padding: 14, minWidth: 0, boxSizing: 'border-box', overflow: 'hidden' }}>
                  <div style={{ fontSize: 13, marginBottom: 10, overflowWrap: 'anywhere' }}>
                    <b>{t.voiceName}</b> · {fmtDur(t.duration)} · {MODELS.find(m => m.id === t.model)?.label || t.model}
                  </div>
                  <audio controls src={t.url} style={{ width: '100%', display: 'block' }} />
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
                    <a className="btn btn-primary" style={{ padding: '6px 14px', fontSize: 13 }} href={t.url} download={t.file}>Download MP3</a>
                    <button className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: 13 }} onClick={() => setText(t.text)}>Reuse script</button>
                    <button className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: 13, color: '#EF4444' }} onClick={() => removeTake(t.id)}>Delete</button>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--fg-muted)', marginTop: 8, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{t.text}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(320px, 100%), 1fr))', gap: 20, marginBottom: 32 }}>
        {/* Clone */}
        <div className="card" style={{ padding: 20 }}>
          <div style={{ fontWeight: 700, fontSize: 16, marginBottom: 4 }}>Clone a voice</div>
          <div style={{ fontSize: 13, color: 'var(--fg-muted)', marginBottom: 12 }}>
            Upload 1 to 5 clean recordings (MP3 or WAV, 30 seconds to 3 minutes each) of one speaker, with no music or background noise.
            Only clone a voice you own or have permission to use.
          </div>
          <input placeholder="Voice name" value={cloneName} onChange={e => setCloneName(e.target.value)} style={{ marginBottom: 8, display: 'block', width: '100%', boxSizing: 'border-box' }} />
          <input placeholder="Description (optional)" value={cloneDesc} onChange={e => setCloneDesc(e.target.value)} style={{ marginBottom: 8, display: 'block', width: '100%', boxSizing: 'border-box' }} />
          <input type="file" style={{ width: '100%', boxSizing: 'border-box' }} accept="audio/*" multiple onChange={e => onCloneFiles(e.target.files)} />
          <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', marginTop: 10, fontSize: 13 }}>
            <input type="checkbox" checked={cloneClean} onChange={e => setCloneClean(e.target.checked)} style={{ width: 'auto', marginTop: 3 }} />
            <span>Remove background noise first (ElevenLabs Voice Isolator)
              {cloneClean && <span style={{ display: 'block', color: 'var(--fg-muted)' }}>
                Uses about {credits(cloneSecs)} credits for {fmtDur(cloneSecs)} of audio, on top of the clone itself.
              </span>}
            </span>
          </label>
          <div style={{ marginTop: 10 }}>
            <button className="btn btn-primary" disabled={!cloneName.trim() || !cloneFiles.length || cloning} onClick={doClone}>
              {cloning ? 'Cloning…' : `Clone voice${cloneFiles.length ? ` (${cloneFiles.length} file${cloneFiles.length > 1 ? 's' : ''})` : ''}`}
            </button>
          </div>
          {cloneMsg && <div style={{ marginTop: 10, fontSize: 13, color: cloneMsg.startsWith('Clone failed') ? '#EF4444' : 'var(--fg-muted)' }}>{cloneMsg}</div>}
        </div>

        {/* Clean audio */}
        <div className="card" style={{ padding: 20 }}>
          <div style={{ fontWeight: 700, fontSize: 16, marginBottom: 4 }}>Clean audio</div>
          <div style={{ fontSize: 13, color: 'var(--fg-muted)', marginBottom: 12 }}>
            Remove background noise from a recording, such as hiss, hum, room tone, traffic or music. Upload a file, pick a method, then download the result.
          </div>
          <input type="file" style={{ width: '100%', boxSizing: 'border-box' }} accept="audio/*,video/mp4" onChange={e => onCleanFile(e.target.files?.[0])} />
          <div style={{ display: 'grid', gap: 8, margin: '12px 0' }}>
            <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', fontSize: 13 }}>
              <input type="radio" name="cleanmode" checked={cleanMode === 'quick'} onChange={() => setCleanMode('quick')} style={{ width: 'auto', marginTop: 3 }} />
              <span><b>Quick clean (free)</b><span style={{ display: 'block', color: 'var(--fg-muted)' }}>Reduces steady noise such as hiss, hum and fans. It won't remove voices, traffic or music.</span></span>
            </label>
            <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', fontSize: 13 }}>
              <input type="radio" name="cleanmode" checked={cleanMode === 'studio'} onChange={() => setCleanMode('studio')} style={{ width: 'auto', marginTop: 3 }} />
              <span><b>Studio clean (ElevenLabs)</b><span style={{ display: 'block', color: 'var(--fg-muted)' }}>
                Isolates the speech and strips almost everything else. Costs 1,000 credits per minute{cleanFile && cleanSecs ? `, so about ${credits(cleanSecs)} for this file` : ''}.
              </span></span>
            </label>
          </div>
          {cleanFile && cleanSecs > MAX_CLEAN_SECONDS && (
            <div style={{ fontSize: 13, color: '#EF4444', marginBottom: 8 }}>This file is over {MAX_CLEAN_SECONDS / 60} minutes. Trim it first.</div>
          )}
          <button className="btn btn-primary" disabled={!cleanFile || cleaning || cleanSecs > MAX_CLEAN_SECONDS} onClick={runClean}>
            {cleaning ? 'Cleaning…' : 'Clean audio'}
          </button>
          {cleanMsg && <div style={{ marginTop: 10, fontSize: 13, color: '#EF4444', wordBreak: 'break-word' }}>{cleanMsg}</div>}
          {cleanOut && (
            <div style={{ marginTop: 14 }}>
              <audio controls src={cleanOut.url} style={{ width: '100%' }} />
              <a className="btn btn-primary" style={{ marginTop: 8, display: 'inline-block', padding: '6px 14px', fontSize: 13 }} href={cleanOut.url} download={cleanOut.file}>Download cleaned MP3</a>
            </div>
          )}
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
                 style={{ padding: 16, outline: voiceId === v.voice_id ? '2px solid var(--accent)' : 'none' }}>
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
                <button className="btn btn-outline" style={{ padding: '6px 12px', fontSize: 13 }} onClick={() => { setVoiceId(v.voice_id); window.scrollTo({ top: 0, behavior: 'smooth' }) }}>
                  {voiceId === v.voice_id ? 'Selected' : 'Use for voiceover'}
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
