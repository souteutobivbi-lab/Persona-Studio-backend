import { useState, useEffect, useRef } from 'react'
import './Personas.css'

const NICHES = [
  'Relationships & Dating',
  'Self-Worth & Motivation',
  'Fitness & Wellness',
  'Luxury Real Estate',
  'Business & Mindset',
  'Travel & Lifestyle',
  'Food & Dining',
  'Comedy & Entertainment',
  'Beauty & Fashion',
  'Finance & Investing',
  'Mental Health & Wellness',
  'Other',
]

const AVATAR_COLORS = [
  'linear-gradient(135deg,#9b59b6,#6c3483)',
  'linear-gradient(135deg,#1a6e78,#0e3d42)',
  'linear-gradient(135deg,#c0392b,#922b21)',
  'linear-gradient(135deg,#27ae60,#1e8449)',
  'linear-gradient(135deg,#e67e22,#ca6f1e)',
  'linear-gradient(135deg,#2e86de,#1a5276)',
]

const VISUAL_STYLES = [
  'Cinematic Gold', 'Blue Hour', 'Warm Terracotta',
  'Midnight Luxury', 'Editorial White', 'Violet Dusk',
]

const STEPS = ['Identity', 'Audience', 'Voice', 'Character', 'Visual style', 'Signature', 'Review']

const EMPTY = {
  name: '', niche: '', niche_custom: '', audience: '',
  elevenlabs_voice_id: '', voice_name: '',
  character_description: '', skillsheet_content: '', skillsheet_name: '',
  ref_images: [],
  lora_style: 'Cinematic Gold', lora_weights_url: '',
  signature_situations: '', recurring_prop: '',
  avatar_color: 'linear-gradient(135deg,#9b59b6,#6c3483)',
}

function Row({ label, val }) {
  return (
    <div className="review-row">
      <span className="review-label">{label}</span>
      <span className="review-val">{val}</span>
    </div>
  )
}

export default function Personas() {
  const [personas, setPersonas]     = useState([])
  const [voices, setVoices]         = useState([])
  const [loading, setLoading]       = useState(true)
  const [imgUrls, setImgUrls]       = useState({})
  const [wizardOpen, setWizardOpen] = useState(false)
  const [step, setStep]             = useState(0)
  const [form, setForm]             = useState(EMPTY)
  const [saving, setSaving]         = useState(false)
  const [error, setError]           = useState('')
  const [sheetMode, setSheetMode]   = useState('upload')
  const fileRef = useRef()
  const imgRef  = useRef()

  useEffect(() => { fetchPersonas(); fetchVoices() }, [])

  const authHeaders = () => ({ 'Authorization': 'Bearer ' + localStorage.getItem('mh_token') })

  async function fetchPersonas() {
    setLoading(true)
    try {
      const r = await fetch('/api/personas', { headers: authHeaders() })
      if (r.ok) {
        const data = await r.json()
        setPersonas(data)
        const urls = {}
        await Promise.all(data.filter(p => p.ref_image_urls && p.ref_image_urls.length > 0).map(async p => {
          try {
            const ir = await fetch('/api/personas/' + p.id + '/ref-image', { headers: authHeaders() })
            if (ir.ok) urls[p.id] = URL.createObjectURL(await ir.blob())
          } catch {}
        }))
        setImgUrls(urls)
      }
    } catch {}
    setLoading(false)
  }

  async function fetchVoices() {
    try {
      const r = await fetch('/api/personas/voices', { headers: authHeaders() })
      if (r.ok) setVoices(await r.json())
    } catch {}
  }

  async function uploadRefImages(pid, files) {
    const arr = Array.from(files);
    for (let i = 0; i < arr.length; i += 5) {
      const batch = arr.slice(i, i + 5);
      const fd = new FormData();
      batch.forEach(f => fd.append('files', f));
      await fetch(`/api/personas/${pid}/character-images`, {
        method: 'POST', headers: authHeaders(), body: fd
      });
    }
    fetchPersonas();
  }
  async function trainLora(personaId) {
    if (!confirm('Start LoRA training for this persona? This takes ~2 minutes and costs ~$2.')) return
    await fetch('/api/personas/' + personaId + '/train-lora', {
      method: 'POST', headers: authHeaders()
    })
    alert('LoRA training started! It will run in the background.')
    fetchPersonas()
  }

  function set(key, val) { setForm(f => ({ ...f, [key]: val })) }

  function openWizard() { setForm(EMPTY); setStep(0); setError(''); setWizardOpen(true) }

  async function handleImageUpload(e) {
    const files = Array.from(e.target.files)
    const urls  = files.map(f => URL.createObjectURL(f))
    set('ref_images', [...form.ref_images, ...urls])
  }

  async function handleSheetFile(e) {
    const file = e.target.files[0]
    if (!file) return
    const text = await file.text()
    set('skillsheet_content', text)
    set('skillsheet_name', file.name)
  }

  function canNext() {
    if (step === 0) return form.name.trim() && form.niche && (form.niche !== 'Other' || form.niche_custom.trim())
    if (step === 1) return form.audience.trim()
    return true
  }

  async function handleSubmit() {
    setSaving(true); setError('')
    try {
      const niche = form.niche === 'Other' ? form.niche_custom : form.niche
      const body = {
        name:                  form.name,
        niche,
        audience:              form.audience,
        voice_tone:            form.voice_name || form.elevenlabs_voice_id || '',
        lora_style:            form.lora_style,
        lora_weights_url:      form.lora_weights_url,
        elevenlabs_voice_id:   form.elevenlabs_voice_id,
        character_description: form.character_description || form.skillsheet_content,
        recurring_prop:        form.recurring_prop,
        avatar_color:          form.avatar_color,
        signature_situations:  form.signature_situations,
      }

      const r = await fetch('/api/personas', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify(body),
      })
      if (!r.ok) { const d = await r.json(); throw new Error(d.detail || 'Save failed') }
      const persona = await r.json()

      if (form.skillsheet_content) {
        const fd = new FormData()
        fd.append('name', (form.skillsheet_name || `${form.name} skill sheet`).replace(/\.[^.]+$/, ''))
        fd.append('niche', niche)
        fd.append('content', form.skillsheet_content)
        fd.append('persona_id', persona.id)
        await fetch('/api/skillsheets', { method: 'POST', headers: authHeaders(), body: fd })
      }

      setWizardOpen(false)
      fetchPersonas()
    } catch (e) { setError(e.message) }
    setSaving(false)
  }

  function renderStep() {
    switch (step) {
      case 0: return (
        <div className="wizard-step-body">
          <h2>Give your persona an identity</h2>
          <label className="field-label">Name
            <input className="field-input" placeholder="e.g. Vivienne"
              value={form.name} onChange={e => set('name', e.target.value)} />
          </label>
          <label className="field-label">Niche
            <select className="field-input" value={form.niche} onChange={e => set('niche', e.target.value)}>
              <option value="">Select a niche...</option>
              {NICHES.map(n => <option key={n}>{n}</option>)}
            </select>
          </label>
          {form.niche === 'Other' && (
            <label className="field-label">Your niche
              <input className="field-input" placeholder="Describe your niche"
                value={form.niche_custom} onChange={e => set('niche_custom', e.target.value)} />
            </label>
          )}
          <div className="field-label">Avatar colour
            <div className="color-row">
              {AVATAR_COLORS.map(c => (
                <button key={c} type="button"
                  className={`color-dot${form.avatar_color === c ? ' selected' : ''}`}
                  style={{ background: c }}
                  onClick={() => set('avatar_color', c)} />
              ))}
            </div>
          </div>
        </div>
      )

      case 1: return (
        <div className="wizard-step-body">
          <h2>Who is your audience?</h2>
          <label className="field-label">Audience description
            <textarea className="field-input field-textarea" rows={5}
              placeholder="e.g. Black British and British-Nigerian women aged 22-40 working on self-worth and relationships"
              value={form.audience} onChange={e => set('audience', e.target.value)} />
          </label>
        </div>
      )

      case 2: return (
        <div className="wizard-step-body">
          <h2>Choose a voice</h2>
          <p className="step-hint">Pick the ElevenLabs voice for this persona. You can change this later.</p>
          {voices.length === 0 && (
            <p className="muted-note">No voices available - set ELEVENLABS_API_KEY in Railway to load voices.</p>
          )}
          <div className="voice-grid">
            {voices.map(v => (
              <button key={v.voice_id} type="button"
                className={`voice-card${form.elevenlabs_voice_id === v.voice_id ? ' selected' : ''}`}
                onClick={() => { set('elevenlabs_voice_id', v.voice_id); set('voice_name', v.name) }}>
                <span className="voice-name">{v.name}</span>
                <span className="voice-meta">{[v.accent, v.gender].filter(Boolean).join(' · ')}</span>
                {v.description && <span className="voice-desc">{v.description}</span>}
              </button>
            ))}
          </div>
        </div>
      )

      case 3: return (
        <div className="wizard-step-body">
          <h2>Define the character</h2>
          <div className="tab-row">
            {[['upload', 'Upload skill sheet'], ['paste', 'Paste text'], ['prompt', 'Write a prompt']].map(([m, l]) => (
              <button key={m} type="button"
                className={`tab-btn${sheetMode === m ? ' active' : ''}`}
                onClick={() => setSheetMode(m)}>{l}</button>
            ))}
          </div>
          {sheetMode === 'upload' && (
            <div className="upload-zone" onClick={() => fileRef.current.click()}>
              <input ref={fileRef} type="file" accept=".txt,.pdf,.md,.doc,.docx" hidden onChange={handleSheetFile} />
              {form.skillsheet_name
                ? <p className="upload-done">✓ {form.skillsheet_name}</p>
                : <><div className="upload-icon">↑</div><p>Click to upload a skill sheet</p><p className="upload-hint">.txt, .md, .pdf, .doc accepted</p></>}
            </div>
          )}
          {sheetMode === 'paste' && (
            <label className="field-label">Skill sheet content
              <textarea className="field-input field-textarea" rows={10}
                placeholder="Paste your full skill sheet here..."
                value={form.skillsheet_content}
                onChange={e => { set('skillsheet_content', e.target.value); set('skillsheet_name', 'pasted-skill-sheet') }} />
            </label>
          )}
          {sheetMode === 'prompt' && (
            <label className="field-label">Character description
              <textarea className="field-input field-textarea" rows={7}
                placeholder="Describe this persona's appearance, personality, backstory and voice..."
                value={form.character_description}
                onChange={e => set('character_description', e.target.value)} />
            </label>
          )}
          <div className="ref-section">
            <div className="field-label">
              Reference images <span className="muted-note">— upload as many as you like</span>
            </div>
            <div className="ref-grid">
              {form.ref_images.map((url, i) => (
                <div key={i} className="ref-thumb">
                  <img src={url} alt="ref" />
                  <button type="button" className="remove-img"
                    onClick={() => set('ref_images', form.ref_images.filter((_, j) => j !== i))}>×</button>
                </div>
              ))}
              <button type="button" className="add-img-btn" onClick={() => imgRef.current.click()}>
                <span>+</span> Add images
              </button>
              <input ref={imgRef} type="file" accept="image/*" multiple hidden onChange={handleImageUpload} />
            </div>
          </div>
        </div>
      )

      case 4: return (
        <div className="wizard-step-body">
          <h2>Visual style</h2>
          <div className="field-label">Visual style</div>
          <div className="style-grid">
            {VISUAL_STYLES.map(s => (
              <button key={s} type="button"
                className={`style-chip${form.lora_style === s ? ' selected' : ''}`}
                onClick={() => set('lora_style', s)}>{s}</button>
            ))}
          </div>
        </div>
      )

      case 5: return (
        <div className="wizard-step-body">
          <h2>Signature details</h2>
          <label className="field-label">Signature setting
            <textarea className="field-input field-textarea" rows={3}
              placeholder="e.g. Seated in a cream upholstered chair, podcast microphone visible, warm studio lighting"
              value={form.signature_situations}
              onChange={e => set('signature_situations', e.target.value)} />
          </label>
          <label className="field-label">Recurring prop
            <input className="field-input" placeholder="e.g. large gold hoop earrings"
              value={form.recurring_prop} onChange={e => set('recurring_prop', e.target.value)} />
          </label>
        </div>
      )

      case 6: return (
        <div className="wizard-step-body">
          <h2>Review and create</h2>
          <div className="review-grid">
            <Row label="Name"           val={form.name} />
            <Row label="Niche"          val={form.niche === 'Other' ? form.niche_custom : form.niche} />
            <Row label="Audience"       val={form.audience} />
            <Row label="Voice"          val={form.voice_name || '(none selected)'} />
            <Row label="Skill sheet"    val={form.skillsheet_name || (form.character_description ? 'Written description' : '(none)')} />
            <Row label="Ref images"     val={form.ref_images.length ? `${form.ref_images.length} image(s)` : '(none)'} />
            <Row label="Visual style"   val={form.lora_style} />
            <Row label="Recurring prop" val={form.recurring_prop || '(none)'} />
          </div>
          {error && <p className="wizard-error">{error}</p>}
        </div>
      )

      default: return null
    }
  }

  return (
    <div className="personas-page">
      <div className="page-header">
        <div>
          <h1>Personas</h1>
          <p className="page-subtitle">AI characters that give your content a consistent face, voice and style.</p>
        </div>
        <button className="btn-primary" onClick={openWizard}>+ New persona</button>
      </div>

      {loading && <p className="muted-note loading">Loading...</p>}

      {!loading && personas.length === 0 && (
        <div className="empty-state">
          <div className="empty-icon">◎</div>
          <h3>No personas yet</h3>
          <p>Create your first AI persona to start generating consistent content.</p>
          <button className="btn-primary" onClick={openWizard}>Create persona</button>
        </div>
      )}

      {personas.length > 0 && (
        <div className="personas-grid">
          {personas.map(p => (
            <div key={p.id} className="persona-card">
              <div className="persona-card-header">
                <div className="persona-avatar" style={{ background: p.avatar_color }}>
                  {p.name ? p.name[0].toUpperCase() : '?'}
                </div>
                <div className="persona-info">
                  <h3 className="persona-name">{p.name}</h3>
                  <span className="persona-niche">{p.niche}</span>
                </div>
              </div>

              {imgUrls[p.id] && <img src={imgUrls[p.id]} alt="ref" className="persona-ref-img" />}

              <div className="persona-card-footer">
              <label style={{cursor:"pointer",padding:"4px 12px",borderRadius:"20px",background:"#f3f4f6",border:"1px solid #ddd",fontSize:"13px",fontWeight:"500"}}>+ Photos<input type="file" multiple accept="image/*" style={{display:"none"}} onChange={(e)=>uploadRefImages(p.id,e.target.files)} /></label>
                <div className="lora-status-row">
                  {p.lora_training_status === 'none' && p.ref_image_urls && p.ref_image_urls.length > 0 && (
                    <button className="train-lora-btn" onClick={() => trainLora(p.id)}>Train LoRA</button>
                  )}
                  {p.lora_training_status === 'none' && (!p.ref_image_urls || p.ref_image_urls.length === 0) && (
                    <span className="lora-status muted">No ref images</span>
                  )}
                  {p.lora_training_status === 'training' && <span className="lora-status training">Training...</span>}
                  {p.lora_training_status === 'ready' && <span className="lora-status ready">LoRA ready</span>}
                  {p.lora_training_status === 'failed' && <span className="lora-status failed">Training failed</span>}
                </div>
                <button className="btn-create-video" onClick={() => window.location.href = '/videos?persona=' + p.id}>
                  Create video
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {wizardOpen && (
        <div className="wizard-overlay" onClick={e => { if (e.target === e.currentTarget) setWizardOpen(false) }}>
          <div className="wizard-modal">
            <div className="wizard-progress">
              {STEPS.map((s, i) => (
                <div key={s} className={`progress-step${i < step ? ' done' : i === step ? ' active' : ''}`}>
                  <div className="progress-dot">{i < step ? '✓' : i + 1}</div>
                  <span className="progress-label">{s}</span>
                </div>
              ))}
            </div>
            <div className="wizard-content">
              {renderStep()}
            </div>
            <div className="wizard-footer">
              <button type="button" className="btn-secondary"
                onClick={() => step === 0 ? setWizardOpen(false) : setStep(s => s - 1)}>
                {step === 0 ? 'Cancel' : 'Back'}
              </button>
              {step < STEPS.length - 1
                ? <button type="button" className="btn-primary"
                    onClick={() => setStep(s => s + 1)} disabled={!canNext()}>Next</button>
                : <button type="button" className="btn-primary"
                    onClick={handleSubmit} disabled={saving}>
                    {saving ? 'Creating...' : 'Create persona'}
                  </button>
              }
            </div>
          </div>
        </div>
      )}
    </div>
  )
}










