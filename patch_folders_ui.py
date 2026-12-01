content = open("static/index.html", encoding="utf-8").read()

# 1. Add persona folders section in sidebar (after sidePersonas div closing)
old_nav = '    <div class="nav-lbl">Documents</div>'
new_nav = '''    <div id="personaFolderSection" style="display:none;">
      <div class="nav-lbl" style="display:flex;align-items:center;justify-content:space-between;">
        <span>Folders</span>
        <span onclick="createPersonaFolder()" style="cursor:pointer;font-size:16px;color:var(--purple);padding:0 4px;" title="New folder">+</span>
      </div>
      <div id="personaFolderList" style="display:flex;flex-direction:column;gap:2px;"></div>
    </div>

    <div class="nav-lbl">Documents</div>'''

if old_nav in content:
    content = content.replace(old_nav, new_nav)
    print("Sidebar folders section: OK")
else:
    print("ERROR: nav-lbl Documents not found")

# 2. Inject JS before </script> or at end of last script tag
folder_js = """
// -- Persona Folders ----------------------------------------------
let _activeFolders = [];

async function loadPersonaFolders(personaId) {
  const sec = document.getElementById('personaFolderSection');
  const list = document.getElementById('personaFolderList');
  if (!personaId) { sec.style.display='none'; return; }
  sec.style.display='block';
  try {
    const token = (window.currentUser && window.supabaseClient)
      ? (await window.supabaseClient.auth.getSession()).data.session?.access_token : '';
    const res = await fetch('/folders', { headers: { Authorization: 'Bearer ' + token } });
    const all = await res.json();
    _activeFolders = all.filter(f => f.persona_id === personaId || !f.persona_id);
    renderPersonaFolders(personaId);
  } catch(e) { console.warn('folders load error', e); }
}

function renderPersonaFolders(personaId) {
  const list = document.getElementById('personaFolderList');
  if (!list) return;
  if (_activeFolders.length === 0) {
    list.innerHTML = '<div style="font-size:12px;color:var(--muted);padding:4px 8px;">No folders yet</div>';
    return;
  }
  list.innerHTML = _activeFolders.map(f => `
    <div class="folder-nav-item" id="fni-${f.id}" style="display:flex;flex-direction:column;gap:0;">
      <div style="display:flex;align-items:center;gap:6px;padding:6px 8px;border-radius:8px;cursor:pointer;transition:background .15s;"
           onmouseover="this.style.background='rgba(255,255,255,.06)'" onmouseout="this.style.background=''"
           onclick="toggleFolderScripts('${f.id}')">
        <span style="font-size:13px;">??</span>
        <span class="folder-nav-name" id="fname-${f.id}"
              ondblclick="startFolderRename('${f.id}',event)"
              style="flex:1;font-size:13px;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${f.name}</span>
        <span id="farrow-${f.id}" style="font-size:10px;color:var(--muted);">?</span>
      </div>
      <div id="fscripts-${f.id}" style="display:none;flex-direction:column;gap:1px;padding-left:20px;"></div>
    </div>
  `).join('');
}

async function toggleFolderScripts(fid) {
  const box = document.getElementById('fscripts-' + fid);
  const arrow = document.getElementById('farrow-' + fid);
  if (!box) return;
  const open = box.style.display === 'flex';
  if (open) { box.style.display='none'; arrow.textContent='?'; return; }
  arrow.textContent='?';
  box.style.display='flex';
  box.innerHTML = '<div style="font-size:11px;color:var(--muted);padding:4px 0;">Loading...</div>';
  try {
    const token = (window.supabaseClient)
      ? (await window.supabaseClient.auth.getSession()).data.session?.access_token : '';
    const res = await fetch('/scripts', { headers: { Authorization: 'Bearer ' + token } });
    const all = await res.json();
    const scripts = all.filter(s => s.folder_id === fid);
    if (scripts.length === 0) {
      box.innerHTML = '<div style="font-size:11px;color:var(--muted);padding:4px 0;">Empty</div>';
    } else {
      box.innerHTML = scripts.map(s => `
        <div onclick="loadSavedScript(${JSON.stringify(s).replace(/"/g,'&quot;')})"
             style="font-size:12px;color:var(--text-muted,#aaa);padding:5px 6px;border-radius:6px;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;transition:background .1s;"
             onmouseover="this.style.background='rgba(255,255,255,.05)'" onmouseout="this.style.background=''">
          ?? ${s.title}
        </div>`).join('');
    }
  } catch(e) { box.innerHTML='<div style="color:red;font-size:11px;">Error</div>'; }
}

function loadSavedScript(s) {
  // Load script into the script editor
  const ta = document.getElementById('scriptText') || document.getElementById('scriptInput') || document.querySelector('textarea');
  if (ta) ta.value = s.content || '';
  showPanel('scripts', document.querySelector('.nav-item'));
}

async function createPersonaFolder() {
  const name = prompt('Folder name:');
  if (!name) return;
  const personaId = window.currentPersonaId || null;
  try {
    const token = (window.supabaseClient)
      ? (await window.supabaseClient.auth.getSession()).data.session?.access_token : '';
    await fetch('/folders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify({ name, persona_id: personaId, icon: 'folder' })
    });
    await loadPersonaFolders(personaId);
  } catch(e) { alert('Error creating folder'); }
}

function startFolderRename(fid, e) {
  e.stopPropagation();
  const span = document.getElementById('fname-' + fid);
  if (!span) return;
  const old = span.textContent;
  span.contentEditable = 'true';
  span.style.outline = '1px solid var(--purple)';
  span.style.borderRadius = '3px';
  span.focus();
  const sel = window.getSelection();
  sel.selectAllChildren(span);
  span.onblur = () => finishFolderRename(fid, span, old);
  span.onkeydown = ev => { if (ev.key==='Enter') { ev.preventDefault(); span.blur(); } if (ev.key==='Escape') { span.textContent=old; span.blur(); } };
}

async function finishFolderRename(fid, span, old) {
  span.contentEditable = 'false';
  span.style.outline = '';
  const name = span.textContent.trim() || old;
  span.textContent = name;
  if (name === old) return;
  try {
    const token = (window.supabaseClient)
      ? (await window.supabaseClient.auth.getSession()).data.session?.access_token : '';
    // PATCH not implemented for folders yet - use delete+recreate workaround
    // For now just update visually; backend PATCH can be added later
  } catch(e) {}
}

// Hook into existing persona selection
const _origShowPersona = window.showPersona;
window.showPersona = function(id, ...args) {
  window.currentPersonaId = id;
  if (_origShowPersona) _origShowPersona(id, ...args);
  loadPersonaFolders(id);
};
"""

# Insert before last </script>
idx = content.rfind('</script>')
if idx >= 0:
    content = content[:idx] + folder_js + content[idx:]
    print("JS injected: OK")
else:
    content += '<script>' + folder_js + '</script>'
    print("JS appended: OK")

with open("static/index.html", "w", encoding="utf-8") as f:
    f.write(content)
print("Done.")
