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
  'All-black power look — sharp fitted blazer with structured shoulders, slim tailored trousers with a clean break, matte black leather belt, minimalist watch, polished oxford shoes, immaculate grooming, commanding and authoritative',
  'Smart casual sophistication — premium neutral linen shirt with rolled sleeves, well-fitted clean chinos in stone or navy, leather loafers, simple silver watch, effortlessly polished without trying too hard',
  'Bold & expressive — rich jewel-tone blouse in emerald or cobalt, statement gold earrings, sleek high-waist trousers, block-heel mules, minimal other accessories to let the colour lead, confident and vibrant',
  'Elevated streetwear — oversized premium jacket in camel or slate grey, crisp white fitted tee underneath, straight-leg dark denim, clean white trainers, subtle layered chain necklace, contemporary and cool',
  'Business formal — impeccably tailored charcoal or navy suit, crisp white poplin shirt, silk tie in a complementary tone, polished black cap-toe shoes, pocket square, authoritative and boardroom-ready',
  'Creative professional — structured turtleneck in black or deep burgundy, well-cut wide-leg trousers, a minimalist neck chain, no rings, clean leather ankle boots, artistic and intellectually confident',
  'Luxe athleisure — fitted high-performance top in deep olive or black, tailored jogger trousers with a clean silhouette, premium trainers, sleek minimal watch, effortlessly active and aspirational',
  'Editorial monochrome — head-to-toe ivory or cream, oversized structured blazer over a fitted turtleneck, straight-leg trousers, beige loafers, one statement accessory such as a scarf, no rings, fashion-forward and bold',
  'Smart feminine — silk or satin blouse in blush or champagne, tailored pencil skirt or wide-leg trousers, a delicate gold necklace, no rings, block-heeled court shoes, polished and elegantly professional',
  'Urban explorer — well-fitted cargo trousers in olive or charcoal, clean fitted crewneck in white or grey marl, leather crossbody bag visible at frame edge, clean boots, modern and grounded',
  'Founder casual — premium unbranded hoodie in charcoal or navy, clean slim-fit dark jeans, minimalist leather trainers, no jewellery, stripped-back Silicon Valley aesthetic, approachable authority',
  'Vintage luxury — tailored camel overcoat worn open over a cream silk blouse, dark fitted trousers, brown leather belt and shoes, gold vintage-style watch, timeless and aspirational',
]
const BACKGROUND_PRESETS = [
  'Warm evening podcast studio — dark walnut desk with subtle wood grain texture, professional podcast microphone on a heavy-duty boom arm angled in from the right at jaw level, acoustic foam panels on the rear wall in dark charcoal, soft warm amber key light from the left casting gentle shadows, complementary fill light from the right at lower intensity, deep bokeh background with out-of-focus bookshelves and warm Edison bulb glow, shallow depth of field with sharp focus on subject face and upper body, intimate creator setup with professional broadcast aesthetic, subject seated upright facing directly into camera, slight downward camera angle at eye level, cinematic colour grade with warm golden-brown tones, rich shadows, subtle lens flare from the key light, 35mm cinematic look, ultra-realistic studio photography quality',
  'Minimal luxury home studio — crisp off-white walls with subtle plaster texture, single large softbox providing clean even illumination from camera left, slim floating shelf behind subject holding a few curated objects, faint shadow gradient on the wall creating depth, neutral warm white colour temperature, shallow depth of field keeping background soft, subject centred in frame with generous negative space either side, modern and uncluttered, editorial magazine quality, airy and sophisticated, 50mm prime lens look',
  'Luxury executive office — subject seated upright in a high-back black leather chair behind a wide polished walnut desk, facing directly into the camera, both hands resting relaxed and flat on the desk surface in front of them, shoulders square, calm confident posture as if mid-conversation, floor-to-ceiling glass windows directly behind the subject revealing a softly blurred city skyline at dusk with warm out-of-focus building lights, dark marble and brushed brass accents, a slim desk lamp and a single closed leather notebook on the desk edge, clean uncluttered tabletop with a subtle reflective sheen, warm key light from the front left with a soft cool fill from the right, gentle rim light from the window outlining the shoulders, deep shallow depth of field with sharp focus on the face and upper body, eye-level camera at medium shot from the chest up, cinematic colour grade with warm golds and deep navy shadows, 35mm cinematic look, ultra-realistic photography quality',
  'Upscale evening living room — deep charcoal and navy interior, plush velvet sofa partially visible, oversized abstract art on the wall behind slightly out of focus, multiple warm-toned Edison pendant lights creating layered ambient glow, floor lamp with a soft diffuser positioned left of frame as key light, candles on a low table adding flicker and warmth in the background bokeh, moody and intimate atmosphere, shallow depth of field, rich cinematic colour grade, golden highlights and deep shadow detail, luxury lifestyle aesthetic, 35mm film quality',
  'Rooftop at golden hour — subject seated on a modern rooftop terrace, blurred city skyline stretching across the background at magic hour, warm orange and amber sky gradient, soft directional golden sunlight from the right acting as natural key light, subtle silver reflector fill from the left, out-of-focus rooftop furniture and string lights creating depth in the background bokeh, slight atmospheric haze adding cinematic depth, shallow depth of field, warm golden-hour colour grade, lifestyle and aspirational aesthetic, natural and effortless energy, ultra-realistic outdoor photography quality',
  'High-end co-working loft — exposed brick wall behind subject with warm directional spotlights, industrial-style steel shelving in soft focus holding plants and books, large arched warehouse windows to the left streaming in diffused natural daylight, warm tungsten pendant lights hanging from exposed ceiling beams adding depth, polished concrete floor reflecting ambient light, clean wooden desk surface visible at frame bottom, creative professional aesthetic, shallow depth of field, warm neutral colour grade balancing daylight and tungsten tones, modern editorial quality',
  'Sleek all-black content studio — pure matte black walls and floor creating infinite void background, single dramatic Rembrandt key light from upper left casting precise shadows, subtle rim light outlining the subject from behind on the right, deep shadow on opposite side creating strong chiaroscuro contrast, minimalist and high-drama aesthetic, shallow depth of field with the subject emerging from darkness, moody and powerful atmosphere, high-contrast monochromatic colour grade with rich blacks and crisp highlights, editorial fashion photography quality, ultra-cinematic',
  'Luxury executive office at Christmas — subject seated upright in a high-back black leather chair behind a wide polished walnut desk, facing directly into the camera, both hands resting relaxed and flat on the desk surface in front of them, shoulders square, calm warm posture as if mid-conversation, floor-to-ceiling glass windows directly behind the subject revealing a softly blurred city skyline at dusk with warm out-of-focus building lights, a tall, full, beautifully decorated Christmas tree standing in the corner beside the window, glowing warm-white fairy lights, red and gold baubles, gold ribbon and a star on top, a few wrapped gifts under it, the tree slightly out of focus so it frames the subject without competing with them, a slim garland along the edge of the desk, dark marble and brushed brass accents, a slim desk lamp and a single closed leather notebook on the desk edge, clean uncluttered tabletop with a subtle reflective sheen, warm key light from the front left with a soft cool fill from the right, gentle rim light from the window outlining the shoulders, twinkling tree lights adding soft golden bokeh in the background, deep shallow depth of field with sharp focus on the face and upper body, eye-level camera at medium shot from the chest up, cinematic colour grade with warm golds, festive reds and deep navy shadows, 35mm cinematic look, ultra-realistic photography quality',
]

function defaultShots(n) { return Array.from({ length: n }, (_, i) => ({ ...DEFAULT_SHOT, index: i })) }

// Turns pasted text into scenes: one scene per line. A leading "1", "1.", "1)" or "1 (0-5)" is ignored.
// Optional "||" splits the visual prompt from a voiceover line.
function parseImportedScenes(text, suffix) {
  const lines = String(text || '').split(/\r?\n/).map(l => l.trim()).filter(Boolean)
  return lines.map((raw, i) => {
    const cleaned = raw.replace(/^\s*\d+\s*(\([^)]*\))?\s*[.:)\-]?\s*/, '')
    const [visual, vo] = cleaned.split('||').map(s => s.trim())
    const prompt = suffix ? `${visual}, ${suffix}` : visual
    return {
      index: i, visual_description: prompt, visual_prompt: prompt, prompt,
      voiceover_text: vo || '', narration: vo || '',
      duration: 5, camera_move: '', mood: '', scene_location: '',
    }
  })
}

// Shrinks a picture in the browser (max 1280 px, JPEG) so the upload stays small.
function fileToDataUrl(file, maxSide = 1280) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Could not read the picture'))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error('That file is not a picture'))
      img.onload = () => {
        const scale = Math.min(1, maxSide / Math.max(img.width, img.height))
        const canvas = document.createElement('canvas')
        canvas.width = Math.round(img.width * scale)
        canvas.height = Math.round(img.height * scale)
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
        resolve(canvas.toDataURL('image/jpeg', 0.9))
      }
      img.src = reader.result
    }
    reader.readAsDataURL(file)
  })
}

const MAX_REFERENCE_IMAGES = 7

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
  const [lipsyncQuality, setLipsyncQuality] = useState('premium')   // talking head: 'premium' (VEED Fabric) | 'standard' (Kling Avatar)
  const [wardrobe, setWardrobe]             = useState('')
  const [background, setBackground]         = useState('')
  const [wardrobeOffset, setWardrobeOffset] = useState(0)
  const [bgOffset, setBgOffset]             = useState(0)
  const [ttsAudioUrl, setTtsAudioUrl]       = useState(null)  // blob URL of generated voiceover
  const [ttsGenerating, setTtsGenerating]   = useState(false)
  // Voice settings (sent to the preview AND to the final video)
  const [ttsModel, setTtsModel]             = useState('eleven_turbo_v2')
  const [ttsStability, setTtsStability]     = useState(0.5)
  const [ttsSimilarity, setTtsSimilarity]   = useState(0.75)
  const [ttsSpeed, setTtsSpeed]             = useState(1.0)
  const [ttsAudioEl, setTtsAudioEl]         = useState(null)
  const [cloneName, setCloneName]           = useState('')
  const [cloneDesc, setCloneDesc]           = useState('')
  const [cloneFiles, setCloneFiles]         = useState([])
  const [cloning, setCloning]               = useState(false)
  const [customVoices, setCustomVoices]     = useState([])

  // Cinematic voiceover
  const [cinematicVoiceover, setCinematicVoiceover] = useState(false)
  const [importText, setImportText]   = useState('')
  const [importSuffix, setImportSuffix] = useState('')
  const [showImport, setShowImport]     = useState(false)
  const [cinematicVoiceId, setCinematicVoiceId]     = useState('')

  // Reference pictures (keep a character looking the same in every scene)
  const [refImages, setRefImages]       = useState([])   // [{ url, preview, name }]
  const [refUploading, setRefUploading] = useState(false)
  const [refError, setRefError]         = useState('')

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
    const n = (!isTalkingHead && scriptScenes.length) ? scriptScenes.length : scenes
    estimateCost(model, n).then(setEstimate)
  }, [model, scenes, scriptScenes.length, isTalkingHead])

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

  async function handleRefFiles(fileList) {
    const files = Array.from(fileList || []).slice(0, MAX_REFERENCE_IMAGES - refImages.length)
    if (!files.length) return
    setRefUploading(true)
    setRefError('')
    try {
      const added = []
      for (const f of files) {
        const dataUrl = await fileToDataUrl(f)
        const token = (() => { try { return localStorage.getItem('mh_token') } catch { return null } })()
        const res = await fetch(`${import.meta.env.VITE_API_URL || ''}/api/videos/reference-image`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
          body: JSON.stringify({ image_base64: dataUrl, filename: f.name }),
        })
        if (!res.ok) {
          const err = await res.json().catch(() => ({}))
          throw new Error(err.detail || `Upload failed (HTTP ${res.status})`)
        }
        const data = await res.json()
        added.push({ url: data.url, preview: dataUrl, name: f.name })
      }
      setRefImages(prev => [...prev, ...added])
    } catch (e) {
      setRefError(e.message)
    } finally {
      setRefUploading(false)
    }
  }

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
        voice_id: isTalkingHead ? (voiceId || undefined) : (cinematicVoiceId || voiceId || undefined),
        voice_audio_url: voiceAudioUrl || undefined,
        voice_settings: isTalkingHead ? {
          model_id: ttsModel, stability: ttsStability,
          similarity_boost: ttsSimilarity, speed: ttsSpeed,
        } : undefined,
        mode,
        voiceover_enabled: isTalkingHead ? true : cinematicVoiceover,
        num_scenes: scenes,          // ← wire scene count through to pipeline
        // Talking-head shot direction
        shot_setup: isTalkingHead ? shotSetup : undefined,
        wardrobe:   isTalkingHead ? (wardrobe || undefined) : undefined,
        background: isTalkingHead ? (background || undefined) : undefined,
        lipsync_quality: isTalkingHead ? lipsyncQuality : undefined,
        // Reference pictures: one = start every scene from it; two or more = use them together
        reference_image_url:  (!isTalkingHead && refImages.length === 1) ? refImages[0].url : undefined,
        reference_image_urls: (!isTalkingHead && refImages.length >= 2) ? refImages.map(r => r.url) : undefined,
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

          {/* import-step1 */}
          {!isTalkingHead && (
            <div className="form-group">
              <button type="button" className="btn btn-outline" style={{ fontSize:13, padding:'6px 12px' }} onClick={() => setShowImport(s => !s)}>
                {showImport ? 'Hide scene import' : 'Or paste my own scenes'}
              </button>
              {showImport && (
                <div className="card" style={{ padding:14, marginTop:10 }}>
                  <div style={{ fontSize:13, color:'var(--fg-muted)', marginBottom:8 }}>
                    One scene per line. A leading number is ignored. This skips the AI script and goes straight to your settings.
                  </div>
                  <textarea rows={8} value={importText} onChange={e => setImportText(e.target.value)}
                            placeholder="Paste one scene prompt per line"
                            style={{ width:'100%', fontSize:13, boxSizing:'border-box', resize:'vertical' }} />
                  <label style={{ fontSize:12, fontWeight:600, display:'block', margin:'10px 0 4px' }}>Add to the end of every scene (optional)</label>
                  <input value={importSuffix} onChange={e => setImportSuffix(e.target.value)}
                         placeholder="e.g. 16:9 widescreen, natural speed, realistic, no text, no logos"
                         style={{ width:'100%', boxSizing:'border-box' }} />
                  <div style={{ marginTop:10 }}>
                    <button type="button" className="btn btn-primary" style={{ fontSize:13, padding:'6px 14px' }}
                            disabled={!importText.trim()}
                            onClick={() => { setScriptScenes(parseImportedScenes(importText, importSuffix.trim())); setTitle(title || `${niche} video`); setShowImport(false); setStep(2) }}>
                      Use these scenes
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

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
                {Array.isArray(s.sources) && s.sources.length > 0 && (
                  <details style={{ marginTop:8 }} onClick={e => e.stopPropagation()}>
                    <summary style={{ fontSize:12, cursor:'pointer', color:'var(--fg-muted)' }}>Sources ({s.sources.length})</summary>
                    <ul style={{ fontSize:12, color:'var(--fg-muted)', margin:'6px 0 0', paddingLeft:18, lineHeight:1.5 }}>
                      {s.sources.map((r, k) => <li key={k}>{r}</li>)}
                    </ul>
                  </details>
                )}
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

            {/* Voice settings */}
            <div style={{ marginTop:16, background:'var(--bg-hover)', borderRadius:'var(--radius-sm)', padding:'14px 18px' }}>
              <div style={{ fontWeight:600, fontSize:14, marginBottom:10 }}>Voice settings</div>
              <label style={{ fontSize:13, fontWeight:600 }}>Model</label>
              <select value={ttsModel} onChange={e => setTtsModel(e.target.value)} style={{ width:'100%', marginTop:4 }}>
                <option value="eleven_turbo_v2">Fast (Turbo v2), English</option>
                <option value="eleven_multilingual_v2">High quality (Multilingual v2), other languages too</option>
              </select>
              {[
                ['Stability', ttsStability, setTtsStability, 0, 1, 0.05, 'Lower is more expressive, higher is steadier'],
                ['Similarity', ttsSimilarity, setTtsSimilarity, 0, 1, 0.05, 'Higher sticks closer to the original voice'],
                ['Speed', ttsSpeed, setTtsSpeed, 0.7, 1.2, 0.05, 'Below 1.00 is slower, above 1.00 is faster'],
              ].map(([label, val, setVal, min, max, step, hint]) => (
                <div key={label} style={{ marginTop:12 }}>
                  <div style={{ display:'flex', justifyContent:'space-between', fontSize:13 }}>
                    <strong>{label}</strong><span>{Number(val).toFixed(2)}</span>
                  </div>
                  <input type="range" min={min} max={max} step={step} value={val}
                    onChange={e => setVal(parseFloat(e.target.value))} style={{ width:'100%' }} />
                  <div style={{ fontSize:12, color:'var(--fg-muted)' }}>{hint}</div>
                </div>
              ))}
              <div style={{ display:'flex', alignItems:'center', gap:12, marginTop:12 }}>
                <button className="btn btn-ghost" style={{ fontSize:12, padding:'6px 12px' }}
                  onClick={() => { setTtsModel('eleven_turbo_v2'); setTtsStability(0.5); setTtsSimilarity(0.75); setTtsSpeed(1.0) }}>
                  Reset to defaults
                </button>
                <span style={{ fontSize:12, color:'var(--fg-muted)' }}>
                  Click Generate or Regenerate voiceover to hear changes. The final video uses these same settings.
                </span>
              </div>
            </div>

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
                      const blob = await generateTTS(voiceId, scriptText, {
                        model_id: ttsModel, stability: ttsStability,
                        similarity_boost: ttsSimilarity, speed: ttsSpeed,
                      })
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
            <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', marginBottom:8 }}>
              <label style={{ marginBottom:0 }}>Wardrobe</label>
              <button
                onClick={() => setWardrobeOffset(o => (o + 4) % WARDROBE_PRESETS.length)}
                style={{ background:'none', border:'1px solid var(--border)', borderRadius:100, padding:'3px 12px', fontSize:12, cursor:'pointer', color:'var(--fg-muted)', display:'flex', alignItems:'center', gap:4 }}
              >↻ More styles</button>
            </div>
            <div style={{ display:'flex', flexDirection:'column', gap:8, marginBottom:10 }}>
              {Array.from({ length: 4 }, (_, i) => WARDROBE_PRESETS[(wardrobeOffset + i) % WARDROBE_PRESETS.length]).map(w => (
                <button
                  key={w}
                  onClick={() => setWardrobe(wardrobe === w ? '' : w)}
                  style={{
                    textAlign:'left', padding:'10px 14px', borderRadius:'var(--radius-sm)',
                    border: wardrobe === w ? '2px solid var(--accent)' : '1px solid var(--border)',
                    background: wardrobe === w ? 'color-mix(in srgb, var(--accent) 10%, transparent)' : 'var(--bg-hover)',
                    cursor:'pointer', fontSize:13, color:'var(--fg)', lineHeight:1.4,
                  }}
                >{w.split(' — ')[0]}<span style={{ color:'var(--fg-muted)', fontWeight:400 }}>{w.includes(' — ') ? ' — ' + w.split(' — ').slice(1).join(' — ') : ''}</span></button>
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
            <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between', marginBottom:8 }}>
              <label style={{ marginBottom:0 }}>Background / setting</label>
              <button
                onClick={() => setBgOffset(o => (o + 4) % BACKGROUND_PRESETS.length)}
                style={{ background:'none', border:'1px solid var(--border)', borderRadius:100, padding:'3px 12px', fontSize:12, cursor:'pointer', color:'var(--fg-muted)', display:'flex', alignItems:'center', gap:4 }}
              >↻ More scenes</button>
            </div>
            <div style={{ display:'flex', flexDirection:'column', gap:8, marginBottom:10 }}>
              {Array.from({ length: 4 }, (_, i) => BACKGROUND_PRESETS[(bgOffset + i) % BACKGROUND_PRESETS.length]).map(b => (
                <button
                  key={b}
                  onClick={() => setBackground(background === b ? '' : b)}
                  style={{
                    textAlign:'left', padding:'10px 14px', borderRadius:'var(--radius-sm)',
                    border: background === b ? '2px solid var(--accent)' : '1px solid var(--border)',
                    background: background === b ? 'color-mix(in srgb, var(--accent) 10%, transparent)' : 'var(--bg-hover)',
                    cursor:'pointer', fontSize:13, color:'var(--fg)', lineHeight:1.4,
                  }}
                >{b.split(' — ')[0]}<span style={{ color:'var(--fg-muted)', fontWeight:400 }}>{b.includes(' — ') ? ' — ' + b.split(' — ').slice(1).join(' — ').substring(0, 80) + '…' : ''}</span></button>
              ))}
            </div>
            <input
              value={BACKGROUND_PRESETS.includes(background) ? '' : background}
              onChange={e => setBackground(e.target.value)}
              placeholder="Or describe your own setting…"
            />
          </div>

          {/* Single portrait shot setup (talking head is one continuous video) */}
          <div className="form-group">
            <label>Portrait shot</label>
            <p style={{ fontSize:13, color:'var(--fg-muted)', marginBottom:12, marginTop:0 }}>
              Your talking head will be one continuous video. Set up the portrait shot once.
            </p>
            <div className="card" style={{ padding:'16px 18px' }}>
              {/* Shot type */}
              <div style={{ marginBottom:10 }}>
                <div style={{ fontSize:12, color:'var(--fg-muted)', marginBottom:6 }}>Shot type</div>
                <div style={{ display:'flex', gap:8, flexWrap:'wrap' }}>
                  {SHOT_TYPES.map(t => (
                    <button
                      key={t}
                      className={['filter-chip', shotSetup[0]?.shot_type === t && 'active'].filter(Boolean).join(' ')}
                      onClick={() => setShotSetup(prev => prev.map((s, j) => j === 0 ? { ...s, shot_type: t } : s))}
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
                      className={['filter-chip', shotSetup[0]?.camera_dir === d && 'active'].filter(Boolean).join(' ')}
                      onClick={() => setShotSetup(prev => prev.map((s, j) => j === 0 ? { ...s, camera_dir: d } : s))}
                    >{d}</button>
                  ))}
                </div>
              </div>

              {/* Optional note */}
              <input
                value={shotSetup[0]?.note || ''}
                onChange={e => setShotSetup(prev => prev.map((s, j) => j === 0 ? { ...s, note: e.target.value } : s))}
                placeholder="Optional direction — gesture, expression, movement…"
                style={{ fontSize:13 }}
              />
            </div>
          </div>

          {/* Lip-sync quality: pick per video, depending on how much it matters */}
          <div className="form-group" style={{ marginTop:4 }}>
            <label>Lip-sync quality</label>
            <div style={{ display:'flex', gap:12, flexWrap:'wrap' }}>
              <button type="button"
                className={['mode-card', lipsyncQuality === 'premium' && 'active'].filter(Boolean).join(' ')}
                onClick={() => setLipsyncQuality('premium')}>
                <div className="mode-label">Premium</div>
                <div className="mode-desc">VEED Fabric. Best face and lip match. About $4.80 per minute of video.</div>
              </button>
              <button type="button"
                className={['mode-card', lipsyncQuality === 'standard' && 'active'].filter(Boolean).join(' ')}
                onClick={() => setLipsyncQuality('standard')}>
                <div className="mode-label">Standard</div>
                <div className="mode-desc">Kling Avatar. Slightly less polished. About $3.40 per minute, roughly 30% cheaper.</div>
              </button>
            </div>
            <div style={{ fontSize:12, color:'var(--fg-muted)', marginTop:6 }}>
              Lip-sync cost only. The portrait image and the voiceover are billed on top.
            </div>
          </div>

          {/* Model + aspect ratio */}
          <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:12, marginTop:4 }}>
            <div className="form-group" style={{ margin:0 }}>
              <label>AI model</label>
              <select value={model} onChange={e => setModel(e.target.value)}>
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name} — ${m.price_per_sec}/sec{m.model_id === 'luma-ray3' ? ' (slow cinematic, low motion)' : m.model_id === 'kling-v3' ? ' ★ best motion' : ''}
                  </option>
                ))}
              </select>
              {model === 'luma-ray3' && (
                <div style={{ fontSize:12, color:'#e67e22', marginTop:4 }}>
                  ⚠️ Luma produces slow cinematic drift — not natural movement. Use Kling v3 for full-body motion.
                </div>
              )}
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
              <div style={{ fontWeight:600, marginBottom:4 }}>Estimated fal.ai cost</div>
              <div style={{ fontSize:24, fontWeight:800, color:'var(--accent)' }}>${estimate.total_usd}</div>
              <div style={{ fontSize:13, color:'var(--fg-muted)' }}>
                {estimate.scenes} scenes × {estimate.seconds_per_scene}s — billed from your fal.ai balance
              </div>
            </div>
          )}

          {error && <div className="create-error">{error}</div>}
          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => setStep(settingsStep - 1)}>← Back</button>
            <button
              className="btn btn-primary"
              disabled={generating}
              onClick={handleCreate}
            >
              {generating ? 'Starting…' : 'Generate video →'}
            </button>
          </div>
        </div>
      )}

      {/* ── Step 2 (cinematic): Settings + review ───────────────────── */}
      {!isTalkingHead && step === settingsStep && (
        <div className="create-panel card">
          <h2 className="create-ttl">Review script & settings</h2>

          <div className="form-group">
            <button type="button" className="btn btn-outline" style={{ fontSize:13, padding:'6px 12px' }} onClick={() => setShowImport(s => !s)}>
              {showImport ? 'Hide scene import' : 'Paste my own scenes'}
            </button>
            {showImport && (
              <div className="card" style={{ padding:14, marginTop:10 }}>
                <div style={{ fontSize:13, color:'var(--fg-muted)', marginBottom:8 }}>
                  One scene per line. A leading number is ignored. Importing replaces the scenes below.
                </div>
                <textarea rows={8} value={importText} onChange={e => setImportText(e.target.value)}
                          placeholder="Paste one scene prompt per line"
                          style={{ width:'100%', fontSize:13, boxSizing:'border-box', resize:'vertical' }} />
                <label style={{ fontSize:12, fontWeight:600, display:'block', margin:'10px 0 4px' }}>Add to the end of every scene (optional)</label>
                <input value={importSuffix} onChange={e => setImportSuffix(e.target.value)}
                       placeholder="e.g. 16:9 widescreen, natural speed, realistic, no text, no logos"
                       style={{ width:'100%', boxSizing:'border-box' }} />
                <div style={{ marginTop:10 }}>
                  <button type="button" className="btn btn-primary" style={{ fontSize:13, padding:'6px 14px' }}
                          disabled={!importText.trim()}
                          onClick={() => { setScriptScenes(parseImportedScenes(importText, importSuffix.trim())); setShowImport(false) }}>
                    Use these scenes
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="form-group">
            <label>Script ({scriptScenes.length} scenes) — edit the visual prompt or voiceover</label>
            <div style={{ display:'flex', flexDirection:'column', gap:10 }}>
              {scriptScenes.map((sc, i) => (
                <div key={i} className="scene-card card" style={{ padding:'14px 16px' }}>
                  <div className="scene-num" style={{ marginBottom:6 }}>Scene {i + 1}</div>
                  <textarea
                    rows={3}
                    value={sc.visual_description || sc.visual_prompt || sc.prompt || ''}
                    onChange={e => {
                      const updated = [...scriptScenes]
                      updated[i] = { ...updated[i], visual_description: e.target.value, visual_prompt: e.target.value, prompt: e.target.value }
                      setScriptScenes(updated)
                    }}
                    style={{ width:'100%', marginBottom:10, fontSize:13, lineHeight:1.5, color:'var(--fg-muted)', resize:'vertical', boxSizing:'border-box' }}
                  />
                  <div style={{ borderTop:'1px solid var(--border)', paddingTop:10 }}>
                    <label style={{ fontSize:11, fontWeight:600, color:'var(--fg-muted)', textTransform:'uppercase', letterSpacing:'0.05em', display:'block', marginBottom:4 }}>
                      Voiceover / script line
                    </label>
                    <textarea
                      rows={2}
                      value={sc.voiceover_text || sc.narration || ''}
                      placeholder="No voiceover yet — will auto-generate, or type your own…"
                      onChange={e => {
                        const updated = [...scriptScenes]
                        updated[i] = { ...updated[i], voiceover_text: e.target.value, narration: e.target.value }
                        setScriptScenes(updated)
                      }}
                      style={{ width:'100%', fontSize:13, lineHeight:1.5, resize:'vertical', boxSizing:'border-box' }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="form-group">
            <label>AI model</label>
            <select value={model} onChange={e => setModel(e.target.value)}>
              {models.map(m => (
                <option key={m.model_id} value={m.model_id}>
                  {m.name} — {m.tier} — ${m.price_per_sec}/sec{m.has_audio ? ' 🔊' : ''}{m.model_id === 'luma-ray3' ? ' (slow cinematic)' : m.model_id === 'kling-v3' ? ' ★ best motion' : ''}
                </option>
              ))}
            </select>
            {model === 'luma-ray3' && (
              <div style={{ fontSize:12, color:'#e67e22', marginTop:4 }}>
                ⚠️ Luma produces slow cinematic drift — not natural movement. Use Kling v3 for full-body motion.
              </div>
            )}
          </div>

          <div className="form-group">
            <label>Aspect ratio</label>
            <div style={{ display:'flex', gap:8 }}>
              {['9:16', '16:9', '1:1'].map(r => (
                <button key={r} className={['filter-chip', aspectRatio === r && 'active'].filter(Boolean).join(' ')} onClick={() => setAR(r)}>{r}</button>
              ))}
            </div>
          </div>

          {/* ── Reference pictures ── */}
          <div className="form-group">
            <label>
              Reference pictures
              <span style={{ fontWeight:400, color:'var(--fg-muted)' }}> (optional — keeps your characters looking the same)</span>
            </label>
            <label className="btn btn-ghost" style={{ cursor: refUploading ? 'default' : 'pointer', fontSize:13, padding:'6px 14px', display:'inline-block', opacity: refImages.length >= MAX_REFERENCE_IMAGES ? 0.5 : 1 }}>
              {refUploading ? 'Uploading…' : '🖼 Upload reference picture(s)'}
              <input
                type="file"
                accept="image/*"
                multiple
                hidden
                disabled={refUploading || refImages.length >= MAX_REFERENCE_IMAGES}
                onChange={e => { handleRefFiles(e.target.files); e.target.value = '' }}
              />
            </label>
            {refImages.length > 0 && (
              <div style={{ display:'flex', gap:10, flexWrap:'wrap', marginTop:10 }}>
                {refImages.map((r, i) => (
                  <div key={r.url} style={{ position:'relative' }}>
                    <img src={r.preview} alt={r.name} style={{ width:72, height:96, objectFit:'cover', borderRadius:8, border:'1px solid var(--border)' }} />
                    <button
                      type="button"
                      onClick={() => setRefImages(prev => prev.filter((_, j) => j !== i))}
                      style={{ position:'absolute', top:-6, right:-6, width:20, height:20, borderRadius:100, border:'none', background:'#DC2626', color:'#fff', fontSize:12, lineHeight:'20px', cursor:'pointer', padding:0 }}
                      aria-label="Remove picture"
                    >✕</button>
                    <div style={{ fontSize:11, color:'var(--fg-muted)', textAlign:'center', marginTop:2 }}>
                      {refImages.length > 1 ? `@Image${i + 1}` : 'Start picture'}
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div style={{ fontSize:12, color:'var(--fg-muted)', marginTop:6 }}>
              {refImages.length === 0 && 'One picture: every scene starts from it (normal price). Two or more (for example a cat and a dog): they are used together in every scene, which costs more per second.'}
              {refImages.length === 1 && 'Every scene will start from this picture, at the normal price.'}
              {refImages.length >= 2 && 'These pictures are used together in every scene. This uses a different, pricier model (about $0.11 per second).'}
            </div>
            {refError && <div className="create-error" style={{ marginTop:8 }}>{refError}</div>}
          </div>

          {/* ── Cinematic voiceover toggle ── */}
          <div className="form-group">
            <label style={{ display:'flex', alignItems:'center', gap:10, cursor:'pointer' }}>
              <input
                type="checkbox"
                checked={cinematicVoiceover}
                onChange={e => setCinematicVoiceover(e.target.checked)}
                style={{ width:18, height:18, cursor:'pointer' }}
              />
              <span>Add voiceover narration</span>
            </label>
            {cinematicVoiceover && (
              <div style={{ marginTop:10 }}>
                <label style={{ fontSize:13, color:'var(--fg-muted)', display:'block', marginBottom:6 }}>Voice</label>
                <select
                  value={cinematicVoiceId}
                  onChange={e => setCinematicVoiceId(e.target.value)}
                  style={{ width:'100%' }}
                >
                  <option value="">— Auto (default voice) —</option>
                  {[...voices, ...customVoices].map(v => (
                    <option key={v.voice_id} value={v.voice_id}>{v.name}</option>
                  ))}
                </select>
                <div style={{ fontSize:12, color:'var(--fg-muted)', marginTop:6 }}>
                  Narration is auto-generated from each scene if not already in the script.
                </div>
              </div>
            )}
          </div>

          {estimate && (
            <div className="cost-estimate card">
              <div style={{ fontWeight:600, marginBottom:4 }}>Estimated fal.ai cost</div>
              <div style={{ fontSize:24, fontWeight:800, color:'var(--accent)' }}>${estimate.total_usd}</div>
              <div style={{ fontSize:13, color:'var(--fg-muted)' }}>
                {estimate.scenes} scenes × {estimate.seconds_per_scene}s — billed from your fal.ai balance
              </div>
            </div>
          )}

          {error && <div className="create-error">{error}</div>}
          <div className="create-footer">
            <button className="btn btn-ghost" onClick={() => setStep(settingsStep - 1)}>← Back</button>
            <button
              className="btn btn-primary"
              disabled={generating}
              onClick={handleCreate}
            >
              {generating ? 'Starting…' : 'Generate video →'}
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
                {videoStatus?.status === 'generating'
                  ? (videoStatus.total_scenes === 1 ? 'Generating talking head…' : 'Generating scenes…')
                  : 'Starting up…'}
              </h2>
              {videoStatus?.status === 'generating' && (
                <>
                  <div style={{ color:'var(--fg-muted)', marginBottom:16 }}>
                    {videoStatus.total_scenes === 1
                      ? 'Portrait · Voiceover · Lip sync'
                      : `Scene ${videoStatus.current_scene} of ${videoStatus.total_scenes}`}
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
