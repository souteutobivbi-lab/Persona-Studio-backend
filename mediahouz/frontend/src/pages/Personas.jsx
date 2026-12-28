import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listPersonas, createPersona, deletePersona, uploadCharacterImages,
         listVoices, startLoraTraining, getLoraTrainingStatus,
         aiGenerateFaces, startAiTrainingSet, getCharacterSheetStatus } from '../api/client'
import './Page.css'
import './Personas.css'

const LORA_STYLES = ['Cinematic Gold', 'Blue Hour', 'Warm Terracotta', 'Midnight Luxury', 'Editorial White', 'Violet Dusk']
const AVATAR_GRADIENTS = [
  'linear-gradient(135deg,#9b59b6,#6c3483)',
  'linear-gradient(135deg,#2c3e50,#4ca1af)',
  'linear-gradient(135deg,#c0392b,#8e44ad)',
  'linear-gradient(135deg,#16a085,#f4d03f)',
  'linear-gradient(135deg,#e74c3c,#f39c12)',
  'linear-gradient(135deg,#2980b9,#6dd5fa)',
]

// Step indices
// 0 Identity | 1 Audience | 2 Voice | 3 Visual style | 4 Character | 5 Signature | 6 Review
const WIZARD_STEPS = ['Identity', 'Audience', 'Voice', 'Visual style', 'Character', 'Signature', 'Review']

const DEFAULT_FORM = {
  name: '', niche: '', audience: '', voice_tone: '',
  lora_style: 'Cinematic Gold',
  lora_weights_url: '',
  elevenlabs_voice_id: '',
  signature_situations: '', recurring_prop: '',
  avatar_color: AVATAR_GRADIENTS[0],
  character_description: '',
}

function getToken() {
  try { return localStorage.getItem('mh_token') } catch { return null }
}
function authHeaders() {
  const t = getToken()
  return t ? { Authorization: `Bearer ${t}` } : {}
}

export default function Personas() {
  const navigate = useNavigate()

  const [personas, setPersonas]   = useState([])
  const [loading, setLoading]     = useState(true)
  const [showWizard, setShowWizard] = useState(false)
  const [step, setStep]           = useState(0)
  const [form, setForm]           = useState({ ...DEFAULT_FORM })
  const [saving, setSaving]       = useState(false)

  // AI persona (wizard step 4): generate faces, pick one, app makes the training images
  const [aiMode, setAiMode]   = useState(false)
  const [aiForm, setAiForm]   = useState({ gender: 'man', age: '30s', ethnicity: '', extra: '' })
  const [aiFaces, setAiFaces] = useState(null)   // { description, urls }
  const [aiPick, setAiPick]   = useState('')
  const [aiBusy, setAiBusy]   = useState(false)
  const [aiError, setAiError] = useState('')

  // Per-persona blob URLs: { [personaId]: [blobUrl, blobUrl, ...] }
  const [imgUrls, setImgUrls]     = useState({})

  // Voice picker
  const [voices, setVoices]           = useState([])
  const [voiceFilter, setVoiceFilter] = useState('All')

  // Character image state (wizard)
  const [refFiles, setRefFiles]       = useState([])
  const [refPreviews, setRefPreviews] = useState([])
  const [charStatus, setCharStatus]   = useState('')
  const fileInputRef = useRef(null)

  // Per-card upload state { [personaId]: 'idle' | 'uploading' | 'done' | 'error' }
  const [cardUploadState, setCardUploadState] = useState({})
  const cardFileInputRef = useRef(null)
  const [uploadTargetId, setUploadTargetId]   = useState(null)

  // LoRA training state per persona card {id: status}
  const [trainingStatus, setTrainingStatus] = useState({})

  useEffect(() => {
    fetchPersonas()
    listVoices().then(setVoices).catch(() => {})
  }, [])

  // While a persona's training images are being generated, check progress every 15s
  useEffect(() => {
    const gen = personas.filter(p => p.character_sheet_status === 'generating')
    if (!gen.length) return
    const t = setInterval(async () => {
      for (const p of gen) {
        const st = await getCharacterSheetStatus(p.persona_id).catch(() => null)
        if (!st) continue
        setPersonas(prev => prev.map(x => x.persona_id === p.persona_id
          ? { ...x, character_sheet_status: st.character_sheet_status, ref_image_urls: st.ref_image_urls }
          : x))
        if (st.character_sheet_status !== 'generating') fetchPersonas()
      }
    }, 15000)
    return () => clearInterval(t)
  }, [personas])

  async function fetchPersonas() {
    setLoading(true)
    try {
      const data = await listPersonas()
      setPersonas(data)
      // Load blob URLs for all personas that have ref images
      const urls = {}
      await Promise.all(
        data
          .filter(p => p.ref_image_urls && p.ref_image_urls.length > 0)
          .map(async p => {
            const blobs = []
            for (let i = 0; i < Math.min(p.ref_image_urls.length, 3); i++) {
              try {
                const r = await fetch(`/api/personas/${p.persona_id}/ref-image?idx=${i}`, {
                  headers: authHeaders(),
                })
                if (r.ok) blobs.push(URL.createObjectURL(await r.blob()))
              } catch {}
            }
            if (blobs.length) urls[p.persona_id] = blobs
          })
      )
      setImgUrls(urls)
    } catch {}
    setLoading(false)
  }

  function openWizard() {
    setForm({ ...DEFAULT_FORM })
    setStep(0)
    setRefFiles([])
    setRefPreviews([])
    setCharStatus('')
    setAiMode(false); setAiFaces(null); setAiPick(''); setAiError('')
    setVoiceFilter('All')
    setShowWizard(true)
  }

  async function handleTrainLora(personaId) {
    setTrainingStatus(ts => ({ ...ts, [personaId]: 'training' }))
    try {
      await startLoraTraining(personaId)
      // Poll every 60s
      const poll = setInterval(async () => {
        const st = await getLoraTrainingStatus(personaId).catch(() => null)
        if (!st) return
        setTrainingStatus(ts => ({ ...ts, [personaId]: st.lora_training_status }))
        if (st.lora_training_status === 'ready') {
          setPersonas(prev => prev.map(p =>
            p.persona_id === personaId
              ? { ...p, lora_weights_url: st.lora_weights_url, lora_training_status: 'ready' }
              : p
          ))
          clearInterval(poll)
        }
        if (st.lora_training_status === 'failed') clearInterval(poll)
      }, 60000)
    } catch (e) {
      setTrainingStatus(ts => ({ ...ts, [personaId]: 'error' }))
      alert(e.message)
    }
  }

  // ── Wizard file picker ───────────────────────────────────────────────────────
  function handleFileChange(e) {
    const files = Array.from(e.target.files || [])
    if (!files.length) return
    refPreviews.forEach(URL.revokeObjectURL)
    const limited = files.slice(0, 25)
    setRefFiles(limited)
    setRefPreviews(limited.map(f => URL.createObjectURL(f)))
  }

  function removePreview(idx) {
    URL.revokeObjectURL(refPreviews[idx])
    setRefFiles(refFiles.filter((_, i) => i !== idx))
    setRefPreviews(refPreviews.filter((_, i) => i !== idx))
  }

  async function handleAiFaces() {
    setAiBusy(true); setAiError(''); setAiPick('')
    try {
      setAiFaces(await aiGenerateFaces(aiForm))
    } catch (e) {
      setAiError(e.message || 'Could not generate faces')
    } finally {
      setAiBusy(false)
    }
  }

  async function handleCreate() {
    setSaving(true)
    try {
      const payload = {
        ...form,
        character_description: (aiMode && aiFaces ? aiFaces.description : form.character_description) || '',
        signature_situations: form.signature_situations.split('\n').map(s => s.trim()).filter(Boolean),
      }
      const p = await createPersona(payload)

      if (aiMode && aiPick && aiFaces) {
        setCharStatus('preparing')
        try {
          await startAiTrainingSet(p.persona_id, { face_url: aiPick, description: aiFaces.description })
          p.character_sheet_status = 'generating'
          p.ref_image_urls = []
        } catch (e) {
          setCharStatus('skipped')
          alert('Persona created, but training images could not start: ' + (e.message || e))
        }
      } else if (refFiles.length >= 2) {
        setCharStatus('uploading')
        try {
          const result = await uploadCharacterImages(p.persona_id, refFiles)
          setCharStatus(result.character_sheet_status === 'preparing' ? 'preparing' : 'done')
          p.ref_image_urls = result.urls
          p.character_sheet_job_id = result.character_sheet_job_id
          p.character_sheet_status = result.character_sheet_status
        } catch {
          setCharStatus('skipped')
        }
      } else {
        setCharStatus('skipped')
      }

      setPersonas(prev => [p, ...prev])
      setShowWizard(false)
      // Reload to get blob URLs for the newly created persona
      fetchPersonas()
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(id) {
    await deletePersona(id)
    setPersonas(prev => prev.filter(p => p.persona_id !== id))
    setImgUrls(prev => { const n = { ...prev }; delete n[id]; return n })
  }

  // ── Per-card photo upload ────────────────────────────────────────────────────
  function triggerCardUpload(personaId) {
    setUploadTargetId(personaId)
    cardFileInputRef.current?.click()
  }

  async function handleCardFileChange(e) {
    const files = Array.from(e.target.files || [])
    if (!files.length || !uploadTargetId) return
    // Reset so the same file can be re-selected
    e.target.value = ''

    if (files.length < 2) {
      alert('Select at least 2 photos.')
      return
    }

    const pid = uploadTargetId
    setCardUploadState(s => ({ ...s, [pid]: 'uploading' }))
    try {
      await uploadCharacterImages(pid, files.slice(0, 25))
      setCardUploadState(s => ({ ...s, [pid]: 'done' }))
      // Reload personas + blob URLs
      await fetchPersonas()
    } catch (err) {
      setCardUploadState(s => ({ ...s, [pid]: 'error' }))
      alert(err.message || 'Upload failed')
    }
  }

  function set(key, val) { setForm(f => ({ ...f, [key]: val })) }

  return (
    <div className="page">
      {/* Hidden file input for per-card photo uploads */}
      <input
        ref={cardFileInputRef}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={handleCardFileChange}
      />

      <div className="page-header">
        <div>
          <h1 className="page-title">Personas</h1>
          <p className="page-sub">AI characters that give your content a consistent identity.</p>
        </div>
        <button className="btn btn-primary" onClick={openWizard}>+ New persona</button>
      </div>

      {loading ? (
        <div className="center-spinner"><div className="spinner" /></div>
      ) : personas.length === 0 && !showWizard ? (
        <div className="empty-state card">
          <div className="empty-icon">◎</div>
          <div className="empty-title">No personas yet</div>
          <div className="empty-sub">Create an AI persona to give your videos a consistent face and voice.</div>
          <button className="btn btn-primary" onClick={openWizard}>Create persona</button>
        </div>
      ) : (
        <div className="persona-grid">
          {personas.map(p => {
            const ts = trainingStatus[p.persona_id] || p.lora_training_status || 'none'
            const hasRefs = p.ref_image_urls?.length >= 10
            const hasWeights = !!p.lora_weights_url
            const cardState = cardUploadState[p.persona_id] || 'idle'
            const blobUrls = imgUrls[p.persona_id] || []

            return (
              <div key={p.persona_id} className="persona-card card">
                <div className="persona-card-header" style={{ background: p.avatar_color }}>
                  {/* Show ref image thumbnails or avatar initial */}
                  {blobUrls.length > 0 ? (
                    <div className="persona-header-imgs">
                      {blobUrls.slice(0, 3).map((url, i) => (
                        <img key={i} src={url} alt="" className="persona-header-thumb" />
                      ))}
                      {p.ref_image_urls.length > 3 && (
                        <div className="persona-header-more">+{p.ref_image_urls.length - 3}</div>
                      )}
                    </div>
                  ) : (
                    <div className="persona-avatar-lg">{p.name[0]}</div>
                  )}
                  {/* Character sheet badge */}
                  {p.character_sheet_status && p.character_sheet_status !== 'none' && (
                    <div className={`char-badge char-badge--${p.character_sheet_status}`}>
                      {p.character_sheet_status === 'ready'    && '✓ AI Character'}
                      {p.character_sheet_status === 'preparing' && 'Building sheet…'}
                      {p.character_sheet_status === 'failed'   && 'Sheet failed'}
                    </div>
                  )}
                </div>

                <div className="persona-card-body">
                  <div className="persona-name">{p.name}</div>
                  <div className="persona-tags">
                    <span className="badge badge-purple">{p.niche}</span>
                    <span className="badge" style={{ background:'var(--bg-hover)', color:'var(--fg-muted)' }}>{p.lora_style}</span>
                  </div>
                  <div className="persona-voice">"{p.voice_tone}"</div>

                  {p.signature_situations?.length > 0 && (
                    <div className="persona-sigs">
                      {p.signature_situations.slice(0, 2).map(s => (
                        <div key={s} className="persona-sig-pill">{s}</div>
                      ))}
                    </div>
                  )}

                  {p.character_sheet_status === 'generating' && (
                    <div className="lora-train-status lora-train-status--training">
                      <span className="spinner" style={{ width:12, height:12, borderWidth:2 }} />
                      Generating training images… {p.ref_image_urls?.length || 0}/21
                    </div>
                  )}
                  {p.character_sheet_status === 'failed' && !hasWeights && (
                    <div className="lora-train-status lora-train-status--failed">Image generation failed</div>
                  )}

                  {/* LoRA training status / button */}
                  {ts === 'training' && (
                    <div className="lora-train-status lora-train-status--training">
                      <span className="spinner" style={{ width:12, height:12, borderWidth:2 }} />
                      Training LoRA… (~15–30 min)
                    </div>
                  )}
                  {(ts === 'ready' || hasWeights) && (
                    <div className="lora-train-status lora-train-status--ready">
                      LoRA trained
                    </div>
                  )}
                  {ts === 'failed' && (
                    <div className="lora-train-status lora-train-status--failed">Training failed</div>
                  )}
                  {!hasWeights && ts !== 'training' && ts !== 'ready' && hasRefs && p.character_sheet_status !== 'generating' && (
                    <button className="btn btn-ghost lora-train-btn" onClick={() => handleTrainLora(p.persona_id)}>
                      Train LoRA
                    </button>
                  )}

                  {/* Upload photos button */}
                  <div className="persona-card-actions" style={{ marginTop: 10 }}>
                    <button
                      className="btn btn-ghost"
                      style={{ fontSize:12, padding:'6px 12px' }}
                      disabled={cardState === 'uploading'}
                      onClick={() => triggerCardUpload(p.persona_id)}
                    >
                      {cardState === 'uploading' ? (
                        <><span className="spinner" style={{ width:11, height:11, borderWidth:2 }} /> Uploading…</>
                      ) : (
                        blobUrls.length > 0 ? 'Replace photos' : 'Upload photos'
                      )}
                    </button>
                    {cardState === 'done' && (
                      <span style={{ fontSize:11, color:'var(--accent)', marginLeft:6 }}>Saved</span>
                    )}
                    {cardState === 'error' && (
                      <span style={{ fontSize:11, color:'#DC2626', marginLeft:6 }}>Failed</span>
                    )}

                    <button
                      className="btn btn-primary"
                      style={{ fontSize:12, padding:'6px 14px' }}
                      onClick={() => navigate(`/app/create?persona=${p.persona_id}`)}
                    >
                      Create video
                    </button>

                    <button
                      className="btn btn-ghost"
                      style={{ fontSize:12, padding:'6px 12px', color:'var(--fg-muted)' }}
                      onClick={() => { if (window.confirm('Delete this persona?')) handleDelete(p.persona_id) }}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* ── Wizard ───────────────────────────────────────────────────── */}
      {showWizard && (
        <div className="wizard-overlay">
          <div className="wizard card">
            <div className="wizard-steps">
              {WIZARD_STEPS.map((s, i) => (
                <div key={s} className={['wizard-step', i === step && 'active', i < step && 'done'].filter(Boolean).join(' ')}>
                  <div className="ws-dot">{i < step ? '✓' : i + 1}</div>
                  <div className="ws-label">{s}</div>
                </div>
              ))}
            </div>

            <div className="wizard-body">
              {/* Step 0 — Identity */}
              {step === 0 && (
                <>
                  <h3 className="wizard-title">Give your persona an identity</h3>
                  <div className="form-group">
                    <label>Name</label>
                    <input value={form.name} onChange={e => set('name', e.target.value)} placeholder="e.g. Vivienne" />
                  </div>
                  <div className="form-group">
                    <label>Niche</label>
                    <input value={form.niche} onChange={e => set('niche', e.target.value)} placeholder="e.g. luxury real estate" />
                  </div>
                  <div className="form-group">
                    <label>Voice tone</label>
                    <input value={form.voice_tone} onChange={e => set('voice_tone', e.target.value)} placeholder="e.g. warm, aspirational, British-accented" />
                  </div>
                  <div className="form-group">
                    <label>Avatar colour</label>
                    <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
                      {AVATAR_GRADIENTS.map(g => (
                        <button
                          key={g}
                          style={{ width:32, height:32, borderRadius:'50%', background:g, border: form.avatar_color === g ? '3px solid var(--accent)' : '2px solid transparent', cursor:'pointer' }}
                          onClick={() => set('avatar_color', g)}
                        />
                      ))}
                    </div>
                  </div>
                </>
              )}

              {/* Step 1 — Audience */}
              {step === 1 && (
                <>
                  <h3 className="wizard-title">Who is this persona for?</h3>
                  <div className="form-group">
                    <label>Target audience</label>
                    <input value={form.audience} onChange={e => set('audience', e.target.value)} placeholder="e.g. High-net-worth property buyers aged 35–55" />
                  </div>
                </>
              )}

              {/* Step 2 — Voice */}
              {step === 2 && (
                <>
                  <h3 className="wizard-title">Choose a voice</h3>
                  <p className="wizard-desc">This voice will be used for the AI voiceover in every video this persona appears in.</p>

                  <div style={{ display:'flex', gap:8, marginBottom:16 }}>
                    {['All', 'Female', 'Male'].map(g => (
                      <button
                        key={g}
                        className={['filter-chip', voiceFilter === g && 'active'].filter(Boolean).join(' ')}
                        onClick={() => setVoiceFilter(g)}
                      >
                        {g}
                      </button>
                    ))}
                  </div>

                  <div className="voice-grid">
                    {voices
                      .filter(v => voiceFilter === 'All' || v.gender === voiceFilter)
                      .map(v => (
                        <button
                          key={v.voice_id}
                          className={['voice-card', form.elevenlabs_voice_id === v.voice_id && 'active'].filter(Boolean).join(' ')}
                          onClick={() => set('elevenlabs_voice_id', v.voice_id)}
                        >
                          <div className="voice-name">{v.name}</div>
                          <div className="voice-meta">
                            {v.accent && <span className="voice-tag">{v.accent}</span>}
                            {v.gender && <span className="voice-tag">{v.gender}</span>}
                          </div>
                          {v.description && <div className="voice-desc">{v.description}</div>}
                          {v.preview_url && (
                            <audio
                              src={v.preview_url}
                              controls
                              preload="none"
                              style={{ width:'100%', height:28, marginTop:8 }}
                              onClick={e => e.stopPropagation()}
                            />
                          )}
                          {form.elevenlabs_voice_id === v.voice_id && (
                            <div className="voice-selected-mark">✓</div>
                          )}
                        </button>
                      ))
                    }
                  </div>

                  {form.elevenlabs_voice_id && (
                    <p style={{ fontSize:13, color:'var(--fg-muted)', marginTop:12 }}>
                      Selected: <strong>{voices.find(v => v.voice_id === form.elevenlabs_voice_id)?.name || form.elevenlabs_voice_id}</strong>
                    </p>
                  )}
                </>
              )}

              {/* Step 3 — Visual style */}
              {step === 3 && (
                <>
                  <h3 className="wizard-title">Visual style & LoRA weights</h3>
                  <div className="form-group">
                    <label>Visual style</label>
                    <div className="lora-grid">
                      {LORA_STYLES.map(s => (
                        <button
                          key={s}
                          className={['lora-pill', form.lora_style === s && 'active'].filter(Boolean).join(' ')}
                          onClick={() => set('lora_style', s)}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="form-group" style={{ marginTop: 20 }}>
                    <label>LoRA weights (URL to .safetensors, or leave empty and train)</label>
                    <input
                      value={form.lora_weights_url}
                      onChange={e => set('lora_weights_url', e.target.value)}
                      placeholder="e.g. username/victoria-sterling-lora"
                    />
                    <div style={{ fontSize: 12, color: 'var(--fg-muted)', marginTop: 4 }}>
                      Trained once per persona — locks face & body across every scene and video.
                      Leave blank to use text-to-video without a fixed character.
                    </div>
                  </div>
                </>
              )}

              {/* Step 4 — Character reference images */}
              {step === 4 && (
                <>
                  <h3 className="wizard-title">Upload character reference images</h3>
                  <p className="wizard-desc">
                    Upload 15–25 photos of your AI influencer for the best likeness: different outfits, backgrounds, angles and hairstyles, a mix of close-ups and full body, not all selfies. At least 10 are needed to train a LoRA.
                    <span className="wizard-optional"> — optional, skip if not needed</span>
                  </p>

                  <div style={{ display:'flex', gap:8, margin:'12px 0' }}>
                    <button className={`btn ${!aiMode ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setAiMode(false)}>Upload photos</button>
                    <button className={`btn ${aiMode ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setAiMode(true)}>Generate with AI</button>
                  </div>

                  {aiMode && (
                    <div>
                      <p className="wizard-desc">
                        Describe the person. The app makes 4 faces to choose from (about $0.10), then about 20 varied
                        images of the face you pick (about $0.80) to train the LoRA on.
                      </p>
                      <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:10 }}>
                        <div>
                          <label>Gender</label>
                          <select value={aiForm.gender} onChange={e => setAiForm(f => ({ ...f, gender: e.target.value }))}>
                            <option value="man">Man</option>
                            <option value="woman">Woman</option>
                          </select>
                        </div>
                        <div>
                          <label>Age</label>
                          <select value={aiForm.age} onChange={e => setAiForm(f => ({ ...f, age: e.target.value }))}>
                            {['20s','30s','40s','50s','60s'].map(a => <option key={a} value={a}>{a}</option>)}
                          </select>
                        </div>
                      </div>
                      <label style={{ marginTop:10, display:'block' }}>Ethnicity / look (optional)</label>
                      <input value={aiForm.ethnicity} placeholder="e.g. Black, South Asian, Mediterranean"
                        onChange={e => setAiForm(f => ({ ...f, ethnicity: e.target.value }))} />
                      <label style={{ marginTop:10, display:'block' }}>Hair and features (optional)</label>
                      <input value={aiForm.extra} placeholder="e.g. short beard, shaved head, warm smile"
                        onChange={e => setAiForm(f => ({ ...f, extra: e.target.value }))} />
                      <button className="btn btn-primary" style={{ marginTop:12 }} onClick={handleAiFaces} disabled={aiBusy}>
                        {aiBusy ? 'Generating faces…' : aiFaces ? 'Generate 4 new faces' : 'Generate 4 faces'}
                      </button>
                      {aiError && <p className="char-warn">{aiError}</p>}
                      {aiFaces && (
                        <>
                          <p className="wizard-desc" style={{ marginTop:12 }}>Click the face to use:</p>
                          <div style={{ display:'grid', gridTemplateColumns:'repeat(4, 1fr)', gap:8 }}>
                            {aiFaces.urls.map(u => (
                              <img key={u} src={u} alt="" onClick={() => setAiPick(u)}
                                style={{ width:'100%', borderRadius:8, cursor:'pointer',
                                         outline: aiPick === u ? '3px solid #9b59b6' : '3px solid transparent' }} />
                            ))}
                          </div>
                          {aiPick && <p className="char-ok">✓ Face chosen. The training images are made when you create the persona.</p>}
                        </>
                      )}
                    </div>
                  )}

                  {!aiMode && (
                    <div style={{ margin:'0 0 12px' }}>
                      <label>Character description (sent with every image)</label>
                      <input value={form.character_description} placeholder="e.g. a man, or a Black woman in her 30s"
                        onChange={e => setForm(f => ({ ...f, character_description: e.target.value }))} />
                    </div>
                  )}

                  {!aiMode && (<>

                  <div
                    className="char-upload-zone"
                    onClick={() => fileInputRef.current?.click()}
                    onDragOver={e => e.preventDefault()}
                    onDrop={e => {
                      e.preventDefault()
                      const files = Array.from(e.dataTransfer.files).filter(f => f.type.startsWith('image/'))
                      if (!files.length) return
                      refPreviews.forEach(URL.revokeObjectURL)
                      const limited = files.slice(0, 25)
                      setRefFiles(limited)
                      setRefPreviews(limited.map(f => URL.createObjectURL(f)))
                    }}
                  >
                    {refPreviews.length === 0 ? (
                      <>
                        <div className="char-upload-icon">📷</div>
                        <div className="char-upload-label">Click or drag photos here</div>
                        <div className="char-upload-hint">15–25 images · varied outfits & backgrounds · JPG/PNG</div>
                      </>
                    ) : (
                      <div className="char-preview-grid">
                        {refPreviews.map((src, i) => (
                          <div key={i} className="char-preview-item">
                            <img src={src} alt="" className="char-preview-img" />
                            <button
                              className="char-preview-remove"
                              onClick={e => { e.stopPropagation(); removePreview(i) }}
                            >×</button>
                          </div>
                        ))}
                        {refPreviews.length < 5 && (
                          <div className="char-preview-add"><span>+</span></div>
                        )}
                      </div>
                    )}
                  </div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/*"
                    multiple
                    hidden
                    onChange={handleFileChange}
                  />

                  {refFiles.length > 0 && refFiles.length < 2 && (
                    <p className="char-warn">Select at least 2 images for the character sheet, or skip this step.</p>
                  )}
                  {refFiles.length >= 2 && (
                    <p className="char-ok">✓ {refFiles.length} image{refFiles.length > 1 ? 's' : ''} selected — reference photos will be stored with this persona.</p>
                  )}
                  </>)}
                </>
              )}

              {/* Step 5 — Signature */}
              {step === 5 && (
                <>
                  <h3 className="wizard-title">Signature situations & prop</h3>
                  <div className="form-group">
                    <label>Signature situations (one per line)</label>
                    <textarea
                      rows={4}
                      value={form.signature_situations}
                      onChange={e => set('signature_situations', e.target.value)}
                      placeholder={"Walking into a sunlit property\nStanding on a penthouse terrace\nPouring morning coffee by floor-to-ceiling windows"}
                    />
                  </div>
                  <div className="form-group">
                    <label>Recurring prop (optional)</label>
                    <input value={form.recurring_prop} onChange={e => set('recurring_prop', e.target.value)} placeholder="e.g. a navy leather portfolio" />
                  </div>
                </>
              )}

              {/* Step 6 — Review */}
              {step === 6 && (
                <>
                  <h3 className="wizard-title">Review your persona</h3>
                  <div className="review-grid">
                    <div className="review-row"><span>Name</span><strong>{form.name || '—'}</strong></div>
                    <div className="review-row"><span>Niche</span><strong>{form.niche || '—'}</strong></div>
                    <div className="review-row"><span>Voice tone</span><strong>{form.voice_tone || '—'}</strong></div>
                    <div className="review-row">
                      <span>ElevenLabs voice</span>
                      <strong>{form.elevenlabs_voice_id
                        ? (voices.find(v => v.voice_id === form.elevenlabs_voice_id)?.name || form.elevenlabs_voice_id)
                        : '— default'}
                      </strong>
                    </div>
                    <div className="review-row"><span>Audience</span><strong>{form.audience || '—'}</strong></div>
                    <div className="review-row"><span>LoRA style</span><strong>{form.lora_style}</strong></div>
                    <div className="review-row"><span>LoRA weights</span><strong>{form.lora_weights_url || '— train after creating'}</strong></div>
                    <div className="review-row"><span>Prop</span><strong>{form.recurring_prop || '—'}</strong></div>
                    <div className="review-row">
                      <span>Reference photos</span>
                      <strong>
                        {refFiles.length >= 2
                          ? `${refFiles.length} photos — train LoRA from the card after saving`
                          : 'None — add from persona card'}
                      </strong>
                    </div>
                  </div>
                </>
              )}
            </div>

            <div className="wizard-footer">
              <button className="btn btn-ghost" onClick={() => { if (step === 0) setShowWizard(false); else setStep(s => s - 1) }}>
                {step === 0 ? 'Cancel' : '← Back'}
              </button>

              {step === 2 && (
                <button
                  className="btn btn-ghost"
                  style={{ marginLeft:'auto', marginRight:8 }}
                  onClick={() => setStep(s => s + 1)}
                >
                  Skip
                </button>
              )}

              {step === 4 && (
                <button
                  className="btn btn-ghost"
                  style={{ marginLeft:'auto', marginRight:8 }}
                  onClick={() => { setRefFiles([]); setRefPreviews([]); setAiMode(false); setAiPick(''); setStep(s => s + 1) }}
                >
                  Skip
                </button>
              )}

              {step < WIZARD_STEPS.length - 1 ? (
                <button
                  className="btn btn-primary"
                  onClick={() => setStep(s => s + 1)}
                  disabled={step === 4 && ((refFiles.length > 0 && refFiles.length < 2) || (aiMode && !aiPick))}
                >
                  Next →
                </button>
              ) : (
                <button className="btn btn-primary" onClick={handleCreate} disabled={saving}>
                  {saving
                    ? <><span className="spinner" style={{width:16,height:16}} /> {charStatus === 'uploading' ? 'Uploading…' : charStatus === 'preparing' ? 'Building sheet…' : 'Creating…'}</>
                    : 'Create persona'}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
