import { useEffect, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { listPersonas, listModels, estimateCost, generateScript, createVideo, getVideoStatus, listSkillSheets, listVoices, cloneVoice, generateTTS } from '../api/client'
import { useAuth } from '../store/auth'
import './Page.css'
import './Create.css'

const NICHES = ['Luxury real estate', 'Fitness & motivation', 'Travel & lifestyle', 'Food & dining', 'Business & mindset', 'Relatable comedy']
const MODES  = [
  { value: 'cinematic',    label: 'Cinematic',       desc: 'Aspirational, visually rich scene-by-scene storytelling' },
  { value: 'talking_head', label: 'Talking head',    desc: 'Short-form persona script — hook, story, CTA' },
  { value: 'narrative_comedy', label: 'Comedy',      desc: 'Deadpan, observational humour' },
]

// Steps differ by mode
const CINEMATIC_STEPS   = ['Niche', 'Script', 'Settings', 'Generating']
const TALKINGHEAD_STEPS = ['Niche', 'Script', 'Choose', 'Voiceover', 'Shot setup', 'Generating']

const SHOT_TYPES   = ['Close-up', 'Medium shot', 'Wide shot']
const CAMERA_DIRS  = ['To camera', '3/4 angle', 'Side profile', 'Away from camera']
const DEFAULT_SHOT = { shot_type: 'Medium shot', camera_dir: 'To camera', note: '' }

const WARDROBE_PRESETS = [
  'All-black power look — fitted blazer, tailored trousers',
  'Smart casual — neutral linen shirt, clean chinos',
  'Bold & expressive — statement colour blouse, minimal accessories',
  'Elevated streetwear — oversized jacket, crisp white tee',
]
const BACKGROUND_PRESETS = [
  'Minimal home studio — soft white walls, warm accent lighting',
  'Modern co-working space — glass partitions, natural daylight',
  'Upscale living room — dark furniture, ambient golden light',
  'Outdoors urban — blurred city background, natural light',
]

function defaultShots(n) { return Array.from({ length: n }, (_, i) => ({ ...DEFAULT_SHOT, index: i })) }

export default function Create() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const [step, setStep]       = useState(0)
  const [niche, setNiche]     = useState('')
  const [mode, setMode]       = useState('cinematic')
  const [model, setModel]     = useState('kling-v3')
  const [scenes, setScenes]   = useState(4)
  const [aspectRatio, setAR]  = useState('9:16')
  const [title, setTitle]     = useState('')
  const [personaId, setPersonaId] = useState(null)
  const [skillSheet, setSkillSheet] = useState('')
  const [selectedSheetId, setSelectedSheetId] = useState(null)
  const [selectedCharLine, setSelectedCharLine] = useState('')
  const [expandedSheet, setExpandedSheet] = useState(null)
  const [visualStyle, setVisualStyle] = useState('Cinematic Gold')

  // Talking-head specific
  const [scriptOptions, setScriptOptions]   = useState([])   // 4 options returned from backend
  const [chosenScript, setChosenScript]     = useState(null) // index of chosen option
  const [voices, setVoices]                 = useState([])
  const [voiceId, setVoiceId]               = useState('')
  const [voiceAudioUrl, setVoiceAudioUrl]   = useState(null) // preview URL after TTS
  const [voiceSearch, setVoiceSearch]       = useState('')
  const [voiceGenderFilter, setVoiceGenderFilter] = useState('All')
  const [voiceAccentFilter, setVoiceAccentFilter] = useState('All')
  const [playingVoiceId, setPlayingVoiceId] = useState(null)
  const [audioRef]                          = useState({ current: null })
  const [previewError, setPreviewError]     = useState('')
  const [shotSetup, setShotSetup]           = useState(defaultShots(4))
  const [wardrobe, setWardrobe]             = useState('')
  const [background, setBackground]         = useState('')
  const [ttsAudioUrl, setTtsAudioUrl]       = useState(null)  // blob URL of generated voiceover
  const [ttsGenerating, setTtsGenerating]   = useState(false)
  const [ttsAudioEl, setTtsAudioEl]         = useState(null)
  const [cloneName, setCloneName]           = useState('')
  const [cloneDesc, setCloneDesc]           = useState('')
  const [cloneFiles, setCloneFiles]         = useState([])
  const [cloning, setCloning]               = useState(false)
  const [customVoices, setCustomVoices]     = useState([])

  const [personas, setPersonas]       = useState([])
  const [skillSheets, setSkillSheets] = useState([])
  const [models, setModels]           = useState([])
  const [estimate, setEstimate]       = useState(null)

  const [scriptScenes, setScriptScenes] = useState([])
  const [generating, setGenerating]     = useState(false)
  const [videoId, setVideoId]           = useState(null)
  const [videoStatus, setVideoStatus]   = useState(null)
  const [error, setError]               = useState('')

  const isTalkingHead = mode === 'talking_head'
  const STEPS = isTalkingHead ? TALKINGHEAD_STEPS : CINEMATIC_STEPS

  // Pre-fill from template or ?persona= query param
  useEffect(() => {
    const tpl = location.state?.template
    if (tpl) {
      setNiche(tpl.niche)
      setSkillSheet(tpl.skill_sheet || '')
      setTitle(tpl.name)
    }
    const params = new URLSearchParams(location.search)
    const pid = params.get('persona')
    if (pid) setPersonaId(Number(pid))
  }, [])

  // Auto-set niche + visual style when persona is selected
  useEffect(() => {
    if (!personaId || !personas.length) return
    const p = personas.find(p => p.persona_id === personaId)
    if (!p) return
    if (p.niche) setNiche(p.niche)
    if (p.lora_style) setVisualStyle(p.lora_style)
    // Auto-set voice if persona has one
    if (p.elevenlabs_voice_id) setVoiceId(p.elevenlabs_voice_id)
  }, [personaId, personas])

  useEffect(() => {
    listPersonas().then(setPersonas)
    listModels().then(setModels)
    listSkillSheets().then(setSkillSheets)
    listVoices().then(setVoices).catch(() => {})
  }, [])

  useEffect(() => {
    if (!model) return
    estimateCost(model, scenes).then(setEstimate)
  }, [model, scenes])

  // Poll video status while generating
  useEffect(() => {
    if (!videoId) return
    const id = setInterval(async () => {
      const st = await getVideoStatus(videoId).catch(() => null)
      if (!st) return
      setVideoStatus(st)
      if (st.status === 'done' || st.status === 'error') clearInterval(id)
    }, 3000)
    return () => clearInterval(id)
  }, [videoId])

  async function handleGenerateScript() {
    setGenerating(true)
    setError('')
    try {
      const res = await generateScript({ niche, mode, scenes_count: scenes, skill_sheet: skillSheet })
      if (res.mode === 'talking_head' && res.scripts) {
        setScriptOptions(res.scripts)
        setChosenScript(0)
        setTitle(title || `${niche} video`)
        setStep(2) // → Choose step
      } else {
        setScriptScenes(res.scenes || [])
        setTitle(title || `${niche} video`)
        setStep(2) // → Settings step (cinematic)
      }
    } catch (e) {
      setError(e.message)
    } finally {
      setGenerating(false)
    }
  }

  // Settings step index differs by mode
  const settingsStep = isTalkingHead ? 4 : 2
  const generatingStep = isTalkingHead ? 5 : 3

  async function handleCreate() {
    setGenerating(true)
    setError('')
    setStep(generatingStep)
    try {
      const chosenScriptText = isTalkingHead && scriptOptions[chosenScript]
        ? scriptOptions[chosenScript].script
        : undefined

      const res = await createVideo({
        title: title || `${niche} video`,
        niche,
        model,
        visual_style: visualStyle,
        aspect_ratio: aspectRatio,
        persona_id: personaId || undefined,
        character_description: selectedCharLine || undefined,
        scenes: isTalkingHead ? [] : scriptScenes,
        script_text: chosenScriptText,
        voice_id: voiceId || undefined,
        voice_audio_url: voiceAudioUrl || undefined,
        mode,
        // Talking-head shot direction
        shot_setup: isTalkingHead ? shotSetup : undefined,
        wardrobe:   isTalkingHead ? (wardrobe || undefined) : undefined,
        background: isTalkingHead ? (background || undefined) : undefined,
      })
      setVideoId(res.video_id)
    } catch (e) {
      setError(e.message)
      setGenerating(false)
    }
  }

  return (
    <div className="page">
      {/* Progress bar */}
      <div className="create-steps">
        {STEPS.map((s, i) => (
          <div key={s} className={['create-step', i === step && 'active', i < step && 'done'].filter(Boolean).join(' ')}>
            <div className="cs-dot">{i < step ? '✓' : i + 1}</div>
            <div className="cs-label">{s}</div>
          </div>
        ))}
      </div>

      {/* ── Step 0: Niche ───────────────────────────────────────────── */}
      {step === 0 && (
        <div className="create-panel card">
          <h2 className="create-ttl">What's this video about?</h2>

          <div className="form-group">
            <label>Niche</label>
            <div className="niche-pill-grid">
              {NICHES.map(n => (
                <button key={n} className={['niche-pill', niche === n && 'active'].filter(Boolean).join(' ')} onClick={() => setNiche(n)}>
                  {n}
                </button>
              ))}
            </div>
            <input
              placeholder="Or type your own niche…"
              value={NICHES.includes(niche) ? '' : niche}
              onChange={e => setNiche(e.target.value)}
              style={{ marginTop:10 }}
            />
          </div>

          <div className="form-group">
            <label>Video style</label>
            <div style={{ display:'flex', gap:12, flexWrap:'wrap' }}>
              {MODES.map(m => (
                <button key={m.value} className={['mode-card', mode === m.value && 'active'].filter(Boolean).join(' ')} onClick={() => setMode(m.value)}>
                  <div className="mode-label">{m.label}</div>
                  <div className="mode-desc">{m.desc}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="form-group">
            <label>Persona (optional)</label>
            <select value={personaId || ''} onChange={e => {
              const id = e.target.value ? Number(e.target.value) : null
              setPersonaId(id)
              if (id) {
                const p = personas.find(p => p.persona_id === id)
                if (p?.lora_style) setVisualStyle(p.lora_style)
                if (p?.elevenlabs_voice_id) setVoiceId(p.elevenlabs_voice_id)
              }
            }}>
              <option value="">No persona</option>
              {personas.map(p => <option key={p.persona_id} value={p.persona_id}>{p.name} · {p.niche}</option>)}
            </select>
            {personaId && (() => {
              const p = personas.find(p => p.persona_id === personaId)
              return p ? (
                <div style={{ fontSize:12, color:'var(--fg-muted)', marginTop:4 }}>
                  {p.ref_image_urls?.length > 0
                    ? `✓ ${p.ref_image_urls.length} reference image${p.ref_image_urls.length > 1 ? 's' : ''} — face & body will stay consistent`
                    : '⚠ No reference images — add photos to this persona for consistent face & body'}
                  {p.elevenlabs_voice_id && <span style={{ marginLeft:8 }}>· 🎙 Voice ready</span>}
                </div>
              ) : null
            })()}
          </div>

          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => navigate('/app')}>Cancel</button>
            <button className="btn btn-primary" disabled={!niche || generating} onClick={() => setStep(1)}>
              Next: Write script →
            </button>
          </div>
        </div>
      )}

      {/* ── Step 1: Script ──────────────────────────────────────────── */}
      {step === 1 && (
        <div className="create-panel card">
          <h2 className="create-ttl">{isTalkingHead ? 'Upload your skill sheet' : 'Generate or write your script'}</h2>

          <div className="form-group">
            <label>Video title</label>
            <input value={title} onChange={e => setTitle(e.target.value)} placeholder={`${niche} — your title`} />
          </div>

          {!isTalkingHead && (
            <div className="form-group">
              <label>Number of scenes</label>
              <div style={{ display:'flex', gap:8 }}>
                {[2,3,4,5,6].map(n => (
                  <button key={n} className={['filter-chip', scenes === n && 'active'].filter(Boolean).join(' ')} onClick={() => setScenes(n)}>
                    {n}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* ── Skill sheet picker ─────────────────────────────────── */}
          <div className="form-group">
            <label>
              Skill sheet
              {isTalkingHead
                ? <span style={{ fontWeight:400, color:'var(--fg-muted)' }}> — defines your persona's voice, structure & topics</span>
                : <span style={{ fontWeight:400, color:'var(--fg-muted)' }}> (optional — defines your character & scene structure)</span>
              }
            </label>

            {skillSheets.length > 0 && (
              <div style={{ display:'flex', flexDirection:'column', gap:8, marginBottom:10 }}>
                {skillSheets.map(s => (
                  <div
                    key={s.id}
                    className={['card', 'ss-picker-card', selectedSheetId === s.id && 'ss-picker-active'].filter(Boolean).join(' ')}
                    style={{ padding:0, overflow:'hidden' }}
                  >
                    <button
                      style={{ width:'100%', display:'flex', alignItems:'center', gap:12, padding:'12px 16px',
                               background:'none', border:'none', cursor:'pointer', color:'var(--fg)', textAlign:'left' }}
                      onClick={() => {
                        const isSelected = selectedSheetId === s.id
                        setSelectedSheetId(isSelected ? null : s.id)
                        setExpandedSheet(expandedSheet === s.id ? null : s.id)
                        if (!isSelected) {
                          setSkillSheet(s.content)
                          setSelectedCharLine(s.character_line || '')
                        } else {
                          setSkillSheet('')
                          setSelectedCharLine('')
                        }
                      }}
                    >
                      <span style={{ fontSize:20 }}>{s.emoji}</span>
                      <div style={{ flex:1, minWidth:0 }}>
                        <div style={{ fontWeight:600, fontSize:14 }}>{s.name}</div>
                        <div style={{ fontSize:12, color:'var(--fg-muted)', marginTop:2 }}>{s.niche}</div>
                      </div>
                      {selectedSheetId === s.id
                        ? <span style={{ fontSize:12, background:'var(--accent)', color:'#fff', padding:'2px 8px', borderRadius:100 }}>Selected</span>
                        : <span style={{ fontSize:11, color:'var(--fg-muted)' }}>▼ preview</span>
                      }
                    </button>
                    {expandedSheet === s.id && (
                      <div style={{ borderTop:'1px solid var(--border)', padding:'12px 16px' }}>
                        <pre style={{ fontFamily:'monospace', fontSize:12, lineHeight:1.6, whiteSpace:'pre-wrap',
                                      wordBreak:'break-word', margin:0, maxHeight:220, overflowY:'auto',
                                      background:'var(--bg-hover)', padding:12, borderRadius:6 }}>
                          {s.content}
                        </pre>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            <div style={{ marginTop:8, display:'flex', gap:10, alignItems:'center', flexWrap:'wrap' }}>
              <label className="btn btn-ghost" style={{ cursor:'pointer', fontSize:13, padding:'6px 14px' }}>
                📄 Upload skill sheet (.txt)
                <input
                  type="file"
                  accept=".txt,.md"
                  hidden
                  onChange={e => {
                    const file = e.target.files?.[0]
                    if (!file) return
                    const reader = new FileReader()
                    reader.onload = ev => {
                      setSkillSheet(ev.target.result)
                      setSelectedSheetId(null)
                      setSelectedCharLine('')
                    }
                    reader.readAsText(file)
                  }}
                />
              </label>
              {skillSheet && !selectedSheetId && (
                <span style={{ fontSize:12, color:'var(--fg-muted)' }}>
                  ✓ Skill sheet loaded ({skillSheet.length} chars)
                  <button onClick={() => setSkillSheet('')} style={{ background:'none', border:'none', cursor:'pointer', color:'var(--fg-muted)', marginLeft:6 }}>✕</button>
                </span>
              )}
            </div>
            <details style={{ marginTop:8 }}>
              <summary style={{ fontSize:12, color:'var(--fg-muted)', cursor:'pointer' }}>
                Or paste skill sheet content
              </summary>
              <textarea
                rows={5}
                value={selectedSheetId ? '' : skillSheet}
                onChange={e => { setSkillSheet(e.target.value); setSelectedSheetId(null); setSelectedCharLine('') }}
                placeholder="Paste your skill sheet content here…"
                style={{ marginTop:8 }}
              />
            </details>
          </div>

          {error && <div className="create-error">{error}</div>}

          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => setStep(0)}>← Back</button>
            <button
              className="btn btn-primary"
              disabled={generating || (isTalkingHead && !skillSheet)}
              onClick={handleGenerateScript}
            >
              {generating
                ? <><span className="spinner" style={{width:16,height:16}} /> Generating…</>
                : isTalkingHead ? 'Generate 4 scripts →' : 'Generate script →'
              }
            </button>
          </div>
        </div>
      )}

      {/* ── Step 2 (talking head): Choose script ────────────────────── */}
      {isTalkingHead && step === 2 && (
        <div className="create-panel card">
          <h2 className="create-ttl">Choose your script</h2>
          <p style={{ color:'var(--fg-muted)', fontSize:14, marginBottom:20 }}>
            4 options generated — pick the one that fits best. You can edit it after.
          </p>

          <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
            {scriptOptions.map((s, i) => (
              <div
                key={i}
                className={['card', 'scene-card', chosenScript === i && 'ss-picker-active'].filter(Boolean).join(' ')}
                style={{ cursor:'pointer', border: chosenScript === i ? '2px solid var(--accent)' : '2px solid transparent' }}
                onClick={() => setChosenScript(i)}
              >
                <div style={{ display:'flex', justifyContent:'space-between', alignItems:'center', marginBottom:8 }}>
                  <div>
                    <span style={{ fontWeight:700, fontSize:14 }}>Option {i + 1}</span>
                    {s.title && <span style={{ fontSize:13, color:'var(--fg-muted)', marginLeft:10 }}>{s.title}</span>}
                    {s.topic && <span style={{ fontSize:12, background:'var(--bg-hover)', padding:'2px 8px', borderRadius:100, marginLeft:8 }}>{s.topic}</span>}
                  </div>
                  {chosenScript === i && <span style={{ fontSize:12, background:'var(--accent)', color:'#fff', padding:'2px 10px', borderRadius:100 }}>Selected</span>}
                </div>
                <p style={{ fontSize:14, lineHeight:1.7, margin:0, whiteSpace:'pre-wrap' }}>{s.script}</p>
                {s.word_count && <div style={{ fontSize:11, color:'var(--fg-muted)', marginTop:8 }}>{s.word_count} words</div>}
              </div>
            ))}
          </div>

          {/* Editable script text */}
          {chosenScript !== null && scriptOptions[chosenScript] && (
            <div className="form-group" style={{ marginTop:20 }}>
              <label>Edit script (optional)</label>
              <textarea
                rows={6}
                value={scriptOptions[chosenScript].script}
                onChange={e => {
                  const updated = [...scriptOptions]
                  updated[chosenScript] = { ...updated[chosenScript], script: e.target.value }
                  setScriptOptions(updated)
                }}
                style={{ fontFamily:'inherit', lineHeight:1.7 }}
              />
            </div>
          )}

          {error && <div className="create-error">{error}</div>}
          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => setStep(1)}>← Back</button>
            <button
              className="btn btn-primary"
              disabled={chosenScript === null}
              onClick={() => setStep(3)}
            >
              Next: Voiceover →
            </button>
          </div>
        </div>
      )}

      {/* ── Step 3 (talking head): Voiceover ────────────────────────── */}
      {isTalkingHead && step === 3 && (() => {
        const allVoices = [...voices, ...customVoices]
        const accents = ['All', ...Array.from(new Set(allVoices.map(v => v.accent).filter(Boolean)))]
        const filtered = allVoices.filter(v => {
          const q = voiceSearch.toLowerCase()
          const matchSearch = !q || v.name.toLowerCase().includes(q) || (v.accent||'').toLowerCase().includes(q) || (v.description||'').toLowerCase().includes(q)
          const matchGender = voiceGenderFilter === 'All' || v.gender === voiceGenderFilter
          const matchAccent = voiceAccentFilter === 'All' || v.accent === voiceAccentFilter
          return matchSearch && matchGender && matchAccent
        })

        async function playPreview(v) {
          if (audioRef.current) { audioRef.current.pause(); audioRef.current = null }
          if (playingVoiceId === v.voice_id) { setPlayingVoiceId(null); return }
          setPreviewError('')
          setPlayingVoiceId('loading_' + v.voice_id)
          try {
            // Fetch via backend proxy (avoids ElevenLabs CORS)
            const res = await fetch(`/api/personas/voices/${v.voice_id}/sample`, {
              headers: { Authorization: `Bearer ${localStorage.getItem('mh_token') || ''}` }
            })
            if (!res.ok) {
              const err = await res.json().catch(() => ({}))
              throw new Error(err.detail || `HTTP ${res.status}`)
            }
            const blob = await res.blob()
            const url = URL.createObjectURL(blob)
            const audio = new Audio(url)
            audioRef.current = audio
            setPlayingVoiceId(v.voice_id)
            await audio.play()
            audio.onended = () => { setPlayingVoiceId(null); URL.revokeObjectURL(url); audioRef.current = null }
          } catch(e) {
            setPlayingVoiceId(null)
            setPreviewError(e.message.includes('400') || e.message.includes('configured')
              ? '⚠ ELEVENLABS_API_KEY not set in Railway — add it to enable voice previews'
              : `Preview failed: ${e.message}`)
          }
        }

        async function handleClone() {
          if (!cloneName || !cloneFiles.length) return
          setCloning(true)
          setError('')
          try {
            const newVoice = await cloneVoice(cloneName, cloneDesc, cloneFiles)
            setCustomVoices(prev => [...prev, newVoice])
            setVoiceId(newVoice.voice_id)
            setCloneName(''); setCloneDesc(''); setCloneFiles([])
          } catch(e) { setError(e.message) }
          finally { setCloning(false) }
        }

        return (
          <div className="create-panel card">
            <h2 className="create-ttl">Voiceover</h2>
            <p style={{ color:'var(--fg-muted)', fontSize:14, marginBottom:20 }}>
              Choose a voice. Personas with a saved voice are pre-selected.
            </p>

            {/* Script preview */}
            <div className="form-group">
              <label>Script</label>
              <div style={{ background:'var(--bg-hover)', borderRadius:'var(--radius-sm)', padding:'12px 16px', fontSize:14, lineHeight:1.7, whiteSpace:'pre-wrap', maxHeight:120, overflowY:'auto' }}>
                {scriptOptions[chosenScript]?.script}
              </div>
            </div>

            {/* Search + filters */}
            <div className="form-group">
              <label>ElevenLabs voice
                {(() => {
                  const persona = personas.find(p => p.persona_id === personaId)
                  return persona?.elevenlabs_voice_id
                    ? <span style={{ fontWeight:400, color:'var(--fg-muted)', marginLeft:8 }}>🎙 Persona voice pre-selected</span>
                    : null
                })()}
              </label>
              <input
                placeholder="Search voices…"
                value={voiceSearch}
                onChange={e => setVoiceSearch(e.target.value)}
                style={{ marginBottom:10 }}
              />
              <div style={{ display:'flex', gap:8, flexWrap:'wrap', marginBottom:12 }}>
                {['All','Female','Male'].map(g => (
                  <button key={g} className={['filter-chip', voiceGenderFilter===g&&'active'].filter(Boolean).join(' ')} onClick={() => setVoiceGenderFilter(g)}>{g}</button>
                ))}
                <span style={{ color:'var(--border)', margin:'0 4px' }}>|</span>
                {accents.map(a => (
                  <button key={a} className={['filter-chip', voiceAccentFilter===a&&'active'].filter(Boolean).join(' ')} onClick={() => setVoiceAccentFilter(a)}>{a}</button>
                ))}
              </div>

              {previewError && <div style={{ fontSize:13, color:'#DC2626', padding:'8px 12px', background:'#FEF2F2', borderRadius:'var(--radius-sm)', marginBottom:8 }}>{previewError}</div>}
              <div style={{ display:'flex', flexDirection:'column', gap:8, maxHeight:360, overflowY:'auto', paddingRight:4 }}>
                {filtered.length === 0 && <div style={{ color:'var(--fg-muted)', fontSize:13, padding:'12px 0' }}>No voices match your filters.</div>}
                {filtered.map(v => (
                  <div
                    key={v.voice_id}
                    className="card"
                    style={{
                      display:'flex', alignItems:'center', gap:12, padding:'10px 14px',
                      border: voiceId === v.voice_id ? '2px solid var(--accent)' : '2px solid transparent',
                      cursor:'pointer', borderRadius:'var(--radius-sm)', flexShrink:0
                    }}
                    onClick={() => { setVoiceId(v.voice_id); setTtsAudioUrl(null); setVoiceAudioUrl(null) }}
                  >
                    <span style={{ fontSize:18 }}>{v.gender === 'Female' ? '👩' : v.gender === 'Male' ? '👨' : '🎙'}</span>
                    <div style={{ flex:1, minWidth:0 }}>
                      <div style={{ fontWeight:600, fontSize:14 }}>{v.name}{v.category==='cloned'&&<span style={{fontSize:11,background:'var(--accent)',color:'#fff',padding:'1px 6px',borderRadius:100,marginLeft:8}}>Custom</span>}</div>
                      <div style={{ fontSize:12, color:'var(--fg-muted)' }}>{v.accent}{v.description ? ` · ${v.description}` : ''}</div>
                    </div>
                    <button
                      onClick={e => { e.stopPropagation(); playPreview(v) }}
                      disabled={playingVoiceId === 'loading_' + v.voice_id}
                      style={{ background:'none', border:'1px solid var(--border)', borderRadius:100, padding:'4px 10px', fontSize:12, cursor:'pointer', color:'var(--fg)', whiteSpace:'nowrap', minWidth:80 }}
                    >
                      {playingVoiceId === 'loading_' + v.voice_id ? '⏳ Loading…'
                        : playingVoiceId === v.voice_id ? '⏹ Stop'
                        : '▶ Preview'}
                    </button>
                    {voiceId === v.voice_id && <span style={{ fontSize:11, background:'var(--accent)', color:'#fff', padding:'2px 8px', borderRadius:100, whiteSpace:'nowrap' }}>Selected</span>}
                  </div>
                ))}
              </div>
            </div>

            {/* Clone voice */}
            <details style={{ marginTop:16 }}>
              <summary style={{ fontSize:14, fontWeight:600, cursor:'pointer', userSelect:'none' }}>
                🎤 Clone a voice
              </summary>
              <div style={{ marginTop:12, display:'flex', flexDirection:'column', gap:10 }}>
                <p style={{ fontSize:13, color:'var(--fg-muted)', margin:0 }}>
                  Upload 1–5 audio clips (MP3/WAV, 30s–3min each) of the voice you want to clone.
                </p>
                <input placeholder="Voice name" value={cloneName} onChange={e => setCloneName(e.target.value)} />
                <input placeholder="Description (optional)" value={cloneDesc} onChange={e => setCloneDesc(e.target.value)} />
                <label className="btn btn-ghost" style={{ cursor:'pointer', fontSize:13, padding:'8px 14px', textAlign:'center' }}>
                  📎 Upload audio files
                  <input type="file" accept="audio/*" multiple hidden onChange={e => setCloneFiles(Array.from(e.target.files))} />
                </label>
                {cloneFiles.length > 0 && (
                  <div style={{ fontSize:12, color:'var(--fg-muted)' }}>
                    {cloneFiles.length} file{cloneFiles.length>1?'s':''} selected: {cloneFiles.map(f=>f.name).join(', ')}
                  </div>
                )}
                <button
                  className="btn btn-primary"
                  disabled={!cloneName || !cloneFiles.length || cloning}
                  onClick={handleClone}
                  style={{ alignSelf:'flex-start' }}
                >
                  {cloning ? <><span className="spinner" style={{width:14,height:14}} /> Cloning…</> : 'Clone & add voice'}
                </button>
              </div>
            </details>

            {/* Generated voiceover player */}
            {ttsAudioUrl && (
              <div style={{ marginTop:16, background:'var(--bg-hover)', borderRadius:'var(--radius-sm)', padding:'16px 20px' }}>
                <div style={{ fontWeight:600, fontSize:14, marginBottom:10 }}>🎙 Your voiceover</div>
                <audio
                  key={ttsAudioUrl}
                  controls
                  autoPlay
                  style={{ width:'100%' }}
                  src={ttsAudioUrl}
                />
                <div style={{ fontSize:12, color:'var(--fg-muted)', marginTop:8 }}>
                  Happy with it? Click <strong>Next: Settings →</strong>. Not quite? Pick a different voice and generate again.
                </div>
              </div>
            )}

            {error && <div className="create-error">{error}</div>}

            <div className="create-footer">
              <button className="btn btn-ghost" onClick={() => setStep(2)}>← Back</button>
              <div style={{ display:'flex', gap:10 }}>
                <button
                  className="btn btn-ghost"
                  disabled={!voiceId || ttsGenerating}
                  onClick={async () => {
                    if (!voiceId) return
                    setTtsGenerating(true)
                    setError('')
                    if (ttsAudioEl) { ttsAudioEl.pause(); setTtsAudioEl(null) }
                    if (ttsAudioUrl) { URL.revokeObjectURL(ttsAudioUrl); setTtsAudioUrl(null) }
                    try {
                      const scriptText = scriptOptions[chosenScript]?.script || ''
                      const blob = await generateTTS(voiceId, scriptText)
                      const url = URL.createObjectURL(blob)
                      setTtsAudioUrl(url)
                      setVoiceAudioUrl(url)
                    } catch(e) {
                      setError(`TTS failed: ${e.message}`)
                    } finally {
                      setTtsGenerating(false)
                    }
                  }}
                >
                  {ttsGenerating
                    ? <><span className="spinner" style={{width:14,height:14}} /> Generating…</>
                    : ttsAudioUrl ? '🔄 Regenerate voiceover' : '🎙 Generate voiceover'}
                </button>
                <button
                  className="btn btn-primary"
                  disabled={!voiceId}
                  onClick={() => setStep(4)}
                >
                  Next: Settings →
                </button>
              </div>
            </div>
          </div>
        )
      })()}

      {/* ── Step 4 (talking head): Shot setup ───────────────────────── */}
      {isTalkingHead && step === settingsStep && (
        <div className="create-panel card">
          <h2 className="create-ttl">Shot setup</h2>
          <p style={{ color:'var(--fg-muted)', fontSize:14, marginBottom:20 }}>
            Define how each scene looks — shot type, camera angle, wardrobe and setting.
          </p>

          {/* Wardrobe presets */}
          <div className="form-group">
            <label>Wardrobe</label>
            <div style={{ display:'flex', flexDirection:'column', gap:8, marginBottom:10 }}>
              {WARDROBE_PRESETS.map(w => (
                <button
                  key={w}
                  onClick={() => setWardrobe(wardrobe === w ? '' : w)}
                  style={{
                    textAlign:'left', padding:'10px 14px', borderRadius:'var(--radius-sm)',
                    border: wardrobe === w ? '2px solid var(--accent)' : '1px solid var(--border)',
                    background: wardrobe === w ? 'color-mix(in srgb, var(--accent) 10%, transparent)' : 'var(--bg-hover)',
                    cursor:'pointer', fontSize:13, color:'var(--fg)', lineHeight:1.4,
                  }}
                >{w}</button>
              ))}
            </div>
            <input
              value={WARDROBE_PRESETS.includes(wardrobe) ? '' : wardrobe}
              onChange={e => setWardrobe(e.target.value)}
              placeholder="Or describe your own wardrobe…"
            />
          </div>

          {/* Background presets */}
          <div className="form-group">
            <label>Background / setting</label>
            <div style={{ display:'flex', flexDirection:'column', gap:8, marginBottom:10 }}>
              {BACKGROUND_PRESETS.map(b => (
                <button
                  key={b}
                  onClick={() => setBackground(background === b ? '' : b)}
                  style={{
                    textAlign:'left', padding:'10px 14px', borderRadius:'var(--radius-sm)',
                    border: background === b ? '2px solid var(--accent)' : '1px solid var(--border)',
                    background: background === b ? 'color-mix(in srgb, var(--accent) 10%, transparent)' : 'var(--bg-hover)',
                    cursor:'pointer', fontSize:13, color:'var(--fg)', lineHeight:1.4,
                  }}
                >{b}</button>
              ))}
            </div>
            <input
              value={BACKGROUND_PRESETS.includes(background) ? '' : background}
              onChange={e => setBackground(e.target.value)}
              placeholder="Or describe your own setting…"
            />
          </div>

          {/* 4 scene shot cards */}
          <div className="form-group">
            <label>Scene shots ({shotSetup.length} scenes)</label>
            <div style={{ display:'flex', flexDirection:'column', gap:14 }}>
              {shotSetup.map((shot, i) => (
                <div key={i} className="card" style={{ padding:'16px 18px' }}>
                  <div style={{ fontWeight:700, fontSize:13, marginBottom:12, color:'var(--fg-muted)' }}>
                    Scene {i + 1}
                    {scriptOptions[chosenScript] && (
                      <span style={{ fontWeight:400, marginLeft:8, fontSize:12 }}>
                        {/* Show first ~60 chars of matching script segment */}
                        {scriptOptions[chosenScript].script.split(/[.!?]/)[i]?.trim().slice(0, 60)}…
                      </span>
                    )}
                  </div>

                  {/* Shot type */}
                  <div style={{ marginBottom:10 }}>
                    <div style={{ fontSize:12, color:'var(--fg-muted)', marginBottom:6 }}>Shot type</div>
                    <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
                      {SHOT_TYPES.map(t => (
                        <button
                          key={t}
                          className={['filter-chip', shot.shot_type === t && 'active'].filter(Boolean).join(' ')}
                          onClick={() => setShotSetup(prev => prev.map((s, j) => j === i ? { ...s, shot_type: t } : s))}
                        >{t}</button>
                      ))}
                    </div>
                  </div>

                  {/* Camera direction */}
                  <div style={{ marginBottom:10 }}>
                    <div style={{ fontSize:12, color:'var(--fg-muted)', marginBottom:6 }}>Camera direction</div>
                    <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
                      {CAMERA_DIRS.map(d => (
                        <button
                          key={d}
                          className={['filter-chip', shot.camera_dir === d && 'active'].filter(Boolean).join(' ')}
                          onClick={() => setShotSetup(prev => prev.map((s, j) => j === i ? { ...s, camera_dir: d } : s))}
                        >{d}</button>
                      ))}
                    </div>
                  </div>

                  {/* Optional scene note */}
                  <input
                    value={shot.note}
                    onChange={e => setShotSetup(prev => prev.map((s, j) => j === i ? { ...s, note: e.target.value } : s))}
                    placeholder="Optional direction — gesture, expression, movement…"
                    style={{ fontSize:13 }}
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Model + aspect ratio */}
          <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:12, marginTop:4 }}>
            <div className="form-group" style={{ margin:0 }}>
              <label>AI model</label>
              <select value={model} onChange={e => setModel(e.target.value)}>
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name} — ${m.price_per_sec}/sec
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group" style={{ margin:0 }}>
              <label>Aspect ratio</label>
              <div style={{ display:'flex', gap:8, marginTop:6 }}>
                {['9:16', '16:9', '1:1'].map(r => (
                  <button key={r} className={['filter-chip', aspectRatio === r && 'active'].filter(Boolean).join(' ')} onClick={() => setAR(r)}>{r}</button>
                ))}
              </div>
            </div>
          </div>

          {estimate && (
            <div className="cost-estimate card" style={{ marginTop:16 }}>
              <div style={{ fontWeight:600, marginBottom:4 }}>Estimated cost</div>
              <div style={{ fontSize:24, fontWeight:800, color:'var(--accent)' }}>{estimate.credits} credits</div>
              <div style={{ fontSize:13, color:'var(--fg-muted)' }}>
                ${estimate.total_usd} · {estimate.scenes} scenes × {estimate.seconds_per_scene}s
              </div>
              {user?.credits < estimate.credits && (
                <div style={{ color:'#DC2626', fontSize:13, marginTop:6 }}>
                  ⚠ You have {user.credits} credits — not enough.
                </div>
              )}
            </div>
          )}

          {error && <div className="create-error">{error}</div>}
          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => setStep(settingsStep - 1)}>← Back</button>
            <button
              className="btn btn-primary"
              disabled={generating || (estimate && user?.credits < estimate.credits)}
              onClick={handleCreate}
            >
              Generate video →
            </button>
          </div>
        </div>
      )}

      {/* ── Step 2 (cinematic): Settings + review ───────────────────── */}
      {!isTalkingHead && step === settingsStep && (
        <div className="create-panel card">
          <h2 className="create-ttl">Review script & settings</h2>

          <div className="form-group">
            <label>Script ({scriptScenes.length} scenes)</label>
            <div style={{ display:'flex', flexDirection:'column', gap:10 }}>
              {scriptScenes.map((sc, i) => (
                <div key={i} className="scene-card card">
                  <div className="scene-num">Scene {i + 1}</div>
                  <div className="scene-prompt">{sc.visual_description || sc.visual_prompt || sc.prompt || JSON.stringify(sc)}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="form-group">
            <label>AI model</label>
            <select value={model} onChange={e => setModel(e.target.value)}>
              {models.map(m => (
                <option key={m.model_id} value={m.model_id}>
                  {m.name} — {m.tier} — ${m.price_per_sec}/sec{m.has_audio ? ' 🔊' : ''}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label>Aspect ratio</label>
            <div style={{ display:'flex', gap:8 }}>
              {['9:16', '16:9', '1:1'].map(r => (
                <button key={r} className={['filter-chip', aspectRatio === r && 'active'].filter(Boolean).join(' ')} onClick={() => setAR(r)}>{r}</button>
              ))}
            </div>
          </div>

          {estimate && (
            <div className="cost-estimate card">
              <div style={{ fontWeight:600, marginBottom:4 }}>Estimated cost</div>
              <div style={{ fontSize:24, fontWeight:800, color:'var(--accent)' }}>{estimate.credits} credits</div>
              <div style={{ fontSize:13, color:'var(--fg-muted)' }}>
                ${estimate.total_usd} · {estimate.scenes} scenes × {estimate.seconds_per_scene}s
              </div>
              {user?.credits < estimate.credits && (
                <div style={{ color:'#DC2626', fontSize:13, marginTop:6 }}>
                  ⚠ You have {user.credits} credits — not enough for this generation.
                </div>
              )}
            </div>
          )}

          {error && <div className="create-error">{error}</div>}
          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => setStep(settingsStep - 1)}>← Back</button>
            <button
              className="btn btn-primary"
              disabled={generating || (estimate && user?.credits < estimate.credits)}
              onClick={handleCreate}
            >
              Generate video →
            </button>
          </div>
        </div>
      )}

      {/* ── Step 3 (cinematic) or Step 5 (talking head): Generating ── */}
      {step === generatingStep && (
        <div className="create-panel card" style={{ textAlign:'center', padding:'60px 40px' }}>
          {(!videoStatus || videoStatus.status === 'pending' || videoStatus.status === 'generating') && (
            <>
              <div className="gen-spinner">
                <div className="spinner" style={{ width:48, height:48, borderWidth:4 }} />
              </div>
              <h2 className="create-ttl" style={{ marginTop:24, marginBottom:8 }}>
                {videoStatus?.status === 'generating' ? 'Generating scenes…' : 'Starting up…'}
              </h2>
              {videoStatus?.status === 'generating' && (
                <>
                  <div style={{ color:'var(--fg-muted)', marginBottom:16 }}>
                    Scene {videoStatus.current_scene} of {videoStatus.total_scenes}
                  </div>
                  <div style={{ width:280, margin:'0 auto', background:'var(--border)', borderRadius:100, height:6 }}>
                    <div style={{ width:`${videoStatus.progress}%`, background:'var(--accent)', height:'100%', borderRadius:100, transition:'width .4s' }} />
                  </div>
                  <div style={{ fontSize:13, color:'var(--fg-muted)', marginTop:8 }}>{videoStatus.progress}%</div>
                </>
              )}
              <p style={{ color:'var(--fg-muted)', fontSize:14, marginTop:24 }}>
                You can leave this page — your video will be in My Videos when it's done.
              </p>
              <button className="btn btn-ghost" style={{ marginTop:20 }} onClick={() => navigate('/app/videos')}>
                Go to My videos →
              </button>
            </>
          )}

          {videoStatus?.status === 'done' && (
            <>
              <div style={{ fontSize:48, marginBottom:16 }}>🎉</div>
              <h2 className="create-ttl">Video ready!</h2>
              <p style={{ color:'var(--fg-muted)', fontSize:14, marginBottom:24 }}>
                Your video has been generated successfully.
              </p>
              {videoStatus.output_path && (
                <div style={{ fontSize:13, color:'var(--fg-muted)', wordBreak:'break-all', background:'var(--bg-hover)', padding:'10px 16px', borderRadius:'var(--radius-sm)', marginBottom:20 }}>
                  {videoStatus.output_path}
                </div>
              )}
              <button className="btn btn-primary" onClick={() => navigate('/app/videos')}>
                View in My videos →
              </button>
            </>
          )}

          {videoStatus?.status === 'error' && (
            <>
              <div style={{ fontSize:48, marginBottom:16 }}>⚠️</div>
              <h2 className="create-ttl">Generation failed</h2>
              <div style={{ color:'#DC2626', fontSize:14, marginBottom:24 }}>{videoStatus.error}</div>
              <div style={{ display:'flex', gap:12, justifyContent:'center' }}>
                <button className="btn btn-ghost" onClick={() => { setStep(settingsStep); setVideoId(null); setVideoStatus(null) }}>Try again</button>
                <button className="btn btn-primary" onClick={() => navigate('/app/videos')}>My videos</button>
              </div>
            </>
          )}

          {error && !videoId && (
            <>
              <div style={{ fontSize:48, marginBottom:16 }}>⚠️</div>
              <h2 className="create-ttl">Could not start</h2>
              <div style={{ color:'#DC2626', fontSize:14, marginBottom:24 }}>{error}</div>
              <button className="btn btn-ghost" onClick={() => { setStep(settingsStep); setError('') }}>← Go back</button>
            </>
          )}
        </div>
      )}
    </div>
  )
}
