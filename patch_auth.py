content = open("static/index.html", "r", encoding="utf-8").read()

# 1. Add Supabase JS SDK in <head> area - insert after <title>
supabase_script = '<script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.39.0/dist/umd/supabase.min.js"></script>\n'
if '@supabase/supabase-js' not in content:
    content = content.replace('<style>', supabase_script + '<style>', 1)
    print("Supabase SDK: OK")
else:
    print("Supabase SDK: already present")

# 2. Add login overlay HTML - insert right after <body> or start of studio div
login_html = """
<!-- LOGIN OVERLAY -->
<div id="loginOverlay" style="position:fixed;inset:0;background:#0d0d14;display:flex;align-items:center;justify-content:center;z-index:9999;flex-direction:column;gap:24px;">
  <div style="text-align:center;margin-bottom:8px;">
    <div style="font-size:28px;font-weight:700;color:#fff;letter-spacing:-0.5px;">MediaHouz</div>
    <div style="font-size:13px;color:#888;margin-top:4px;">Creator Studio</div>
  </div>
  <div style="background:#1a1a2e;border:1px solid #2a2a3e;border-radius:16px;padding:32px;width:320px;display:flex;flex-direction:column;gap:16px;">
    <div id="loginError" style="color:#ff6b6b;font-size:12px;text-align:center;display:none;"></div>
    <input id="loginEmail" type="email" placeholder="Email" style="background:#0d0d1a;border:1px solid #2a2a3e;border-radius:8px;padding:12px 14px;color:#fff;font-size:14px;outline:none;width:100%;box-sizing:border-box;">
    <input id="loginPass" type="password" placeholder="Password" style="background:#0d0d1a;border:1px solid #2a2a3e;border-radius:8px;padding:12px 14px;color:#fff;font-size:14px;outline:none;width:100%;box-sizing:border-box;">
    <button onclick="doLogin()" style="background:#7c3aed;border:none;color:#fff;padding:13px;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;transition:opacity .2s;" onmouseover="this.style.opacity='.85'" onmouseout="this.style.opacity='1'">Sign in</button>
    <div style="text-align:center;font-size:12px;color:#666;">
      <span onclick="doSignup()" style="color:#a78bfa;cursor:pointer;">Create account</span>
    </div>
  </div>
</div>
"""

if 'loginOverlay' not in content:
    content = content.replace('<div id="studio"', login_html + '\n<div id="studio"', 1)
    print("Login overlay: OK")
else:
    print("Login overlay: already present")

# 3. Add auth + persona sync JS before closing </script> of our injected block
auth_js = """
// -- Auth + Supabase Init -----------------------------------------
let _sbClient = null;
let _sbUser = null;

async function initSupabase() {
  try {
    const res = await fetch('/config');
    const cfg = await res.json();
    if (!cfg.supabase_url || !cfg.supabase_anon_key) return;
    _sbClient = supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key);
    window.supabaseClient = _sbClient;

    // Check existing session
    const { data: { session } } = await _sbClient.auth.getSession();
    if (session) {
      _sbUser = session.user;
      onLoggedIn();
    } else {
      document.getElementById('loginOverlay').style.display = 'flex';
    }
  } catch(e) {
    console.warn('Supabase init failed', e);
    // Fall through to local mode
    document.getElementById('loginOverlay').style.display = 'none';
  }
}

async function doLogin() {
  const email = document.getElementById('loginEmail').value.trim();
  const pass = document.getElementById('loginPass').value;
  const err = document.getElementById('loginError');
  err.style.display = 'none';
  try {
    const { data, error } = await _sbClient.auth.signInWithPassword({ email, password: pass });
    if (error) { err.textContent = error.message; err.style.display = 'block'; return; }
    _sbUser = data.user;
    onLoggedIn();
  } catch(e) { err.textContent = 'Login failed'; err.style.display = 'block'; }
}

async function doSignup() {
  const email = document.getElementById('loginEmail').value.trim();
  const pass = document.getElementById('loginPass').value;
  const err = document.getElementById('loginError');
  err.style.display = 'none';
  if (!email || !pass) { err.textContent = 'Enter email and password'; err.style.display = 'block'; return; }
  try {
    const { data, error } = await _sbClient.auth.signUp({ email, password: pass });
    if (error) { err.textContent = error.message; err.style.display = 'block'; return; }
    err.style.color = '#4ade80'; err.textContent = 'Check your email to confirm signup.'; err.style.display = 'block';
  } catch(e) { err.textContent = 'Signup failed'; err.style.display = 'block'; }
}

async function onLoggedIn() {
  document.getElementById('loginOverlay').style.display = 'none';
  await syncPersonasFromDB();
}

// -- Persona Sync -------------------------------------------------
async function getAuthToken() {
  if (!_sbClient) return '';
  const { data: { session } } = await _sbClient.auth.getSession();
  return session?.access_token || '';
}

async function syncPersonasFromDB() {
  try {
    const token = await getAuthToken();
    const res = await fetch('/personas-sync', { headers: { Authorization: 'Bearer ' + token } });
    if (!res.ok) return;
    const dbPersonas = await res.json();
    if (dbPersonas && dbPersonas.length > 0) {
      // Merge DB personas with local - DB wins for matching names
      const localPersonas = S.personas || [];
      const merged = [...dbPersonas];
      localPersonas.forEach(lp => {
        if (!merged.find(dp => dp.name === lp.name)) merged.push(lp);
      });
      S.personas = merged;
      saveAll();
      renderSidePersonas();
      renderCreatePersonas && renderCreatePersonas();
    } else if (S.personas && S.personas.length > 0) {
      // Push local personas to DB
      await pushPersonasToDB();
    }
  } catch(e) { console.warn('Persona sync error', e); }
}

async function pushPersonasToDB() {
  try {
    const token = await getAuthToken();
    await fetch('/personas-sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify(S.personas)
    });
  } catch(e) { console.warn('Persona push error', e); }
}

// Override saveAll to also sync personas
const _origSaveAll = window.saveAll;
window.saveAll = function() {
  if (_origSaveAll) _origSaveAll();
  if (_sbUser) pushPersonasToDB();
};

// Init on load
initSupabase();
"""

idx = content.rfind('// -- Persona Folders --')
if idx >= 0:
    content = content[:idx] + auth_js + '\n\n' + content[idx:]
    print("Auth JS: OK")
else:
    idx = content.rfind('</script>')
    content = content[:idx] + auth_js + content[idx:]
    print("Auth JS appended: OK")

open("static/index.html", "w", encoding="utf-8").write(content)
print("Done.")
