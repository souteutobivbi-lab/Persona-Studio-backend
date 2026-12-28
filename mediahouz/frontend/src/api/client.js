/**
 * MediaHouz API client
 * Wraps fetch with JWT auth, base URL, and JSON handling.
 */

const BASE = import.meta.env.VITE_API_URL || ''   // empty = same origin (proxied in dev)

function getToken() {
  try { return localStorage.getItem('mh_token') } catch { return null }
}

function saveToken(token) {
  try { localStorage.setItem('mh_token', token) } catch {}
}

function clearToken() {
  try { localStorage.removeItem('mh_token') } catch {}
}

async function request(method, path, body, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...opts.headers }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body != null ? JSON.stringify(body) : undefined,
  })

  if (res.status === 401) {
    clearToken()
    // Only redirect if this isn't the hydration check itself
    if (!path.includes('/api/auth/me')) {
      window.location.href = '/'
    }
    throw new Error('Unauthorized')
  }

  const data = await res.json().catch(() => ({}))

  if (!res.ok) {
    const msg = data?.detail || data?.message || `HTTP ${res.status}`
    throw new Error(msg)
  }

  return data
}

const get  = (path, opts)       => request('GET',    path, null, opts)
const post = (path, body, opts) => request('POST',   path, body, opts)
const patch= (path, body, opts) => request('PATCH',  path, body, opts)
const del  = (path, opts)       => request('DELETE', path, null, opts)

// ── Auth ─────────────────────────────────────────────────────────────────────

export async function register(email, password, displayName) {
  const data = await post('/api/auth/register', { email, password, display_name: displayName })
  saveToken(data.access_token)
  return data
}

export async function login(email, password) {
  // OAuth2 form-encoded
  const body = new URLSearchParams({ username: email, password })
  const res = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  })
  const data = await res.json()
  if (!res.ok) throw new Error(data?.detail || 'Login failed')
  saveToken(data.access_token)
  return data
}

export async function getMe() {
  return get('/api/auth/me')
}

export function logout() {
  clearToken()
}

// ── Videos ───────────────────────────────────────────────────────────────────

export async function createVideo(payload) {
  return post('/api/videos', payload)
}

export async function getVideoStatus(id) {
  return get(`/api/videos/${id}/status`)
}

export async function listVideos() {
  return get('/api/videos')
}

export async function deleteVideo(id) {
  return del(`/api/videos/${id}`)
}

// ── Scripts ──────────────────────────────────────────────────────────────────

export async function generateScript(payload) {
  return post('/api/scripts/generate', payload)
}

export async function saveScript(payload) {
  return post('/api/scripts', payload)
}

export async function listScripts() {
  return get('/api/scripts')
}

export async function getScript(id) {
  return get(`/api/scripts/${id}`)
}

export async function updateScript(id, payload) {
  return patch(`/api/scripts/${id}`, payload)
}

export async function deleteScript(id) {
  return del(`/api/scripts/${id}`)
}

// ── Personas ─────────────────────────────────────────────────────────────────

export async function createPersona(payload) {
  return post('/api/personas', payload)
}

export async function listPersonas() {
  return get('/api/personas')
}

export async function getPersona(id) {
  return get(`/api/personas/${id}`)
}

export async function updatePersona(id, payload) {
  return patch(`/api/personas/${id}`, payload)
}

export async function deletePersona(id) {
  return del(`/api/personas/${id}`)
}

export async function uploadCharacterImages(personaId, files) {
  const token = getToken()
  const formData = new FormData()
  for (const f of files) formData.append('files', f)
  const res = await fetch(`${BASE}/api/personas/${personaId}/character-images`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`)
  return data
}

export async function aiGenerateFaces(payload) {
  return post('/api/personas/ai/faces', payload)
}

export async function startAiTrainingSet(personaId, payload) {
  return post(`/api/personas/${personaId}/ai/training-set`, payload)
}

export async function getCharacterSheetStatus(personaId) {
  return get(`/api/personas/${personaId}/character-sheet-status`)
}

export async function listVoices() {
  return get('/api/personas/voices')
}

export async function getVoiceStatus() {
  return get('/api/personas/voices/status')
}

export async function generateTTS(voiceId, text, options = {}) {
  const token = getToken()
  const res = await fetch(`${BASE}/api/personas/voices/tts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify({ voice_id: voiceId, text, ...options }),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data?.detail || `HTTP ${res.status}`)
  }
  return res.blob()
}

export async function cloneVoice(name, description, audioFiles, clean = false) {
  const token = getToken()
  const formData = new FormData()
  formData.append('name', name)
  formData.append('description', description || '')
  for (const f of audioFiles) formData.append('files', f)
  formData.append('clean', clean ? 'true' : 'false')
  const res = await fetch(`${BASE}/api/personas/voices/clone`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`)
  return data
}

export async function deleteVoice(voiceId) {
  return del(`/api/personas/voices/${voiceId}`)
}

export async function cleanAudio(file, mode = 'quick') {
  const token = getToken()
  const formData = new FormData()
  formData.append('file', file)
  formData.append('mode', mode)
  const res = await fetch(`${BASE}/api/personas/voices/clean`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(typeof data?.detail === 'string' ? data.detail : JSON.stringify(data?.detail || `HTTP ${res.status}`))
  }
  return res.blob()
}

export async function startLoraTraining(personaId) {
  return post(`/api/personas/${personaId}/train-lora`, {})
}

export async function getLoraTrainingStatus(personaId) {
  return get(`/api/personas/${personaId}/train-lora/status`)
}

// ── Skill sheets ─────────────────────────────────────────────────────────────

export async function listSkillSheets() {
  return get('/api/skill-sheets')
}

export async function getSkillSheet(id) {
  return get(`/api/skill-sheets/${id}`)
}

export async function createSkillSheet(payload) {
  return post('/api/skill-sheets', payload)
}

export async function cloneSkillSheet(id) {
  return post(`/api/skill-sheets/${id}/clone`, {})
}

export async function updateSkillSheet(id, payload) {
  return patch(`/api/skill-sheets/${id}`, payload)
}

export async function deleteSkillSheet(id) {
  return del(`/api/skill-sheets/${id}`)
}

// ── Misc ─────────────────────────────────────────────────────────────────────

export async function listTemplates() {
  return get('/api/templates')
}

export async function listModels() {
  return get('/api/models')
}

export async function estimateCost(modelId, scenes = 4, seconds = 5) {
  return get(`/api/models/${modelId}/estimate?scenes=${scenes}&seconds=${seconds}`)
}

export async function updateSettings(payload) {
  return patch('/api/settings', payload)
}
