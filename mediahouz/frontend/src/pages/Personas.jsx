import { useEffect, useState } from 'react'
import { listPersonas, createPersona, deletePersona } from '../api/client'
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

const WIZARD_STEPS = ['Identity', 'Audience', 'Visual style', 'Signature', 'Review']

const DEFAULT_FORM = {
  name: '', niche: '', audience: '', voice_tone: '',
  lora_style: 'Cinematic Gold', signature_situations: '', recurring_prop: '',
  avatar_color: AVATAR_GRADIENTS[0],
}

export default function Personas() {
  const [personas, setPersonas] = useState([])
  const [loading, setLoading]   = useState(true)
  const [showWizard, setShowWizard] = useState(false)
  const [step, setStep] = useState(0)
  const [form, setForm] = useState({ ...DEFAULT_FORM })
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    listPersonas().then(setPersonas).finally(() => setLoading(false))
  }, [])

  function openWizard() { setForm({ ...DEFAULT_FORM }); setStep(0); setShowWizard(true) }

  async function handleCreate() {
    setSaving(true)
    try {
      const payload = {
        ...form,
        signature_situations: form.signature_situations.split('\n').map(s => s.trim()).filter(Boolean),
      }
      const p = await createPersona(payload)
      setPersonas(prev => [p, ...prev])
      setShowWizard(false)
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(id) {
    await deletePersona(id)
    setPersonas(prev => prev.filter(p => p.persona_id !== id))
  }

  function set(key, val) { setForm(f => ({ ...f, [key]: val })) }

  return (
    <div className="page">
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
          {personas.map(p => (
            <div key={p.persona_id} className="persona-card card">
              <div className="persona-card-header" style={{ background: p.avatar_color }}>
                <div className="persona-avatar-lg">{p.name[0]}</div>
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
                    {p.signature_situations.slice(0,2).map(s => (
                      <div key={s} className="persona-sig-pill">{s}</div>
                    ))}
                  </div>
                )}
                <div className="persona-card-actions">
                  <button
                    className="btn btn-ghost"
                    style={{ fontSize:12, padding:'6px 12px' }}
                    onClick={() => { if (confirm('Delete this persona?')) handleDelete(p.persona_id) }}
                  >
                    Delete
                  </button>
                </div>
              </div>
            </div>
          ))}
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

              {step === 1 && (
                <>
                  <h3 className="wizard-title">Who is this persona for?</h3>
                  <div className="form-group">
                    <label>Target audience</label>
                    <input value={form.audience} onChange={e => set('audience', e.target.value)} placeholder="e.g. High-net-worth property buyers aged 35–55" />
                  </div>
                </>
              )}

              {step === 2 && (
                <>
                  <h3 className="wizard-title">Choose a visual style (LoRA)</h3>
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
                </>
              )}

              {step === 3 && (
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

              {step === 4 && (
                <>
                  <h3 className="wizard-title">Review your persona</h3>
                  <div className="review-grid">
                    <div className="review-row"><span>Name</span><strong>{form.name || '—'}</strong></div>
                    <div className="review-row"><span>Niche</span><strong>{form.niche || '—'}</strong></div>
                    <div className="review-row"><span>Voice</span><strong>{form.voice_tone || '—'}</strong></div>
                    <div className="review-row"><span>Audience</span><strong>{form.audience || '—'}</strong></div>
                    <div className="review-row"><span>LoRA style</span><strong>{form.lora_style}</strong></div>
                    <div className="review-row"><span>Prop</span><strong>{form.recurring_prop || '—'}</strong></div>
                  </div>
                </>
              )}
            </div>

            <div className="wizard-footer">
              <button className="btn btn-ghost" onClick={() => { if (step === 0) setShowWizard(false); else setStep(s => s - 1) }}>
                {step === 0 ? 'Cancel' : '← Back'}
              </button>
              {step < WIZARD_STEPS.length - 1 ? (
                <button className="btn btn-primary" onClick={() => setStep(s => s + 1)}>Next →</button>
              ) : (
                <button className="btn btn-primary" onClick={handleCreate} disabled={saving}>
                  {saving ? <span className="spinner" style={{width:16,height:16}} /> : 'Create persona'}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
