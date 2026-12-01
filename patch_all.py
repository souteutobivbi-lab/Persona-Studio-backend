with open("main.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

# 1. Fix imports (line index 2)
lines[2] = 'from fastapi import FastAPI, Form, UploadFile, File, Depends, Header, HTTPException, Request\n'
print("Imports: OK")

# 2. Replace root route (0-indexed 71-78) with landing+app routes
new_root = [
    '@app.get("/")\n',
    'async def root():\n',
    '    lp = Path(__file__).parent / "static" / "landing.html"\n',
    '    ip = Path(__file__).parent / "static" / "index.html"\n',
    '    p = lp if lp.exists() else ip\n',
    '    return FileResponse(str(p))\n',
    '\n',
    '@app.get("/app")\n',
    'async def app_page():\n',
    '    p = Path(__file__).parent / "static" / "index.html"\n',
    '    return FileResponse(str(p))\n',
]
lines = lines[:71] + new_root + lines[79:]
print("Routes: OK")

# Recalculate pipeline line (added 3 lines, so old 998 -> 1001)
offset = len(new_root) - (79 - 71)  # 11 - 8 = 3

with open("main.py", "w", encoding="utf-8") as f:
    f.writelines(lines)

# Re-read after route patch
with open("main.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

# 3. Replace flashtalk pipeline (find by content)
start = None
for i, l in enumerate(lines):
    if "Stage 4: Generate video with flashtalk" in l:
        start = i
        break

if start is None:
    print("Pipeline: flashtalk marker not found!")
else:
    # Find end of old pipeline block (up to Stage 5 download block end ~line start+17)
    # Old block: lines start..start+17 (inclusive of urllib.request.urlretrieve line)
    end = start
    for j in range(start, start+25):
        if j < len(lines) and "urllib.request.urlretrieve(output_url" in lines[j]:
            end = j + 1
            break

    new_pipeline = [
        '        # Stage 4: Kling 2.5 motion clips + sync-lipsync\n',
        '        import asyncio as _aio, urllib.request as _ur2\n',
        '        DEFAULT_PROMPTS = [\n',
        '            "subtle natural head movement, slight body sway, confident presenter, cinematic",\n',
        '            "gentle breathing, slight lean forward, engaged storytelling, warm lighting",\n',
        '            "natural eye movement, slight hand gesture, authoritative delivery, bokeh",\n',
        '            "smooth camera drift, confident posture shift, direct eye contact, professional",\n',
        '        ]\n',
        '        N_CLIPS = 4\n',
        '\n',
        '        set_job(jid, {"status": "running", "stage": "kling_motion_clips", "progress": 35})\n',
        '        print(f"[{jid}] Kling 2.5 generating {N_CLIPS} motion clips in parallel...")\n',
        '\n',
        '        async def _gen_clip(idx, prompt):\n',
        '            r = fal_client.subscribe("fal-ai/kling-video/v2.5/standard/image-to-video", arguments={\n',
        '                "image_url": portrait_url, "prompt": prompt, "duration": "5", "aspect_ratio": "9:16",\n',
        '            })\n',
        '            url = (r.get("video") or {}).get("url") or r.get("url","")\n',
        '            cp = str(OUTPUT_DIR / f"{jid}_clip{idx}.mp4")\n',
        '            _ur2.urlretrieve(url, cp)\n',
        '            print(f"[{jid}] Clip {idx} done")\n',
        '            return cp\n',
        '\n',
        '        clip_paths = await _aio.gather(*[_gen_clip(i, DEFAULT_PROMPTS[i]) for i in range(N_CLIPS)])\n',
        '\n',
        '        set_job(jid, {"status": "running", "stage": "concat_clips", "progress": 55})\n',
        '        concat_list = str(OUTPUT_DIR / f"{jid}_concat.txt")\n',
        '        with open(concat_list, "w") as cf:\n',
        '            for cp in clip_paths:\n',
        "                cf.write(\"file '\" + cp + \"'\\n\")\n",
        '        silent_path = str(OUTPUT_DIR / f"{jid}_silent.mp4")\n',
        '        subprocess.run([\n',
        '            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,\n',
        '            "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-an", silent_path\n',
        '        ], capture_output=True, check=True)\n',
        '\n',
        '        set_job(jid, {"status": "running", "stage": "lipsync", "progress": 65})\n',
        '        print(f"[{jid}] Running sync-lipsync...")\n',
        '        silent_url = fal_client.upload_file(silent_path)\n',
        '        ls_result = fal_client.subscribe("fal-ai/sync-lipsync", arguments={\n',
        '            "video_url": silent_url, "audio_url": audio_url,\n',
        '            "sync_mode": "bounce", "output_format": "mp4",\n',
        '        })\n',
        '        output_url = (ls_result.get("video") or {}).get("url") or ls_result.get("url","")\n',
        '        if not output_url:\n',
        '            raise Exception("No URL from sync-lipsync: " + str(ls_result))\n',
        '        print(f"[{jid}] Lipsync done")\n',
        '\n',
        '        # Stage 5: Download\n',
        '        set_job(jid, {"status": "running", "stage": "downloading", "progress": 80})\n',
        '        raw_path = str(OUTPUT_DIR / f"{jid}_raw.mp4")\n',
        '        _ur2.urlretrieve(output_url, raw_path)\n',
    ]
    lines = lines[:start] + new_pipeline + lines[end:]
    print(f"Pipeline: replaced lines {start}-{end}")

with open("main.py", "w", encoding="utf-8") as f:
    f.writelines(lines)

# 4. Append folders + scripts endpoints
endpoints = '''

# ---------------------------------------------------------------------------
# Folders
# ---------------------------------------------------------------------------
@app.get("/folders")
async def get_folders(authorization: str = Header(None)):
    if not sb: return []
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    r = sb.table("folders").select("*").eq("user_id", uid).order("created_at").execute()
    return r.data or []

@app.post("/folders")
async def create_folder(request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    d = await request.json()
    row = {"user_id": uid, "name": d.get("name","New Folder"), "icon": d.get("icon","folder"), "persona_id": d.get("persona_id")}
    r = sb.table("folders").insert(row).execute()
    return r.data[0] if r.data else {}

@app.delete("/folders/{fid}")
async def delete_folder(fid: str, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    sb.table("folders").delete().eq("id", fid).eq("user_id", uid).execute()
    return {"ok": True}

# ---------------------------------------------------------------------------
# Saved Scripts
# ---------------------------------------------------------------------------
@app.get("/scripts")
async def get_scripts(authorization: str = Header(None)):
    if not sb: return []
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    r = sb.table("saved_scripts").select("*").eq("user_id", uid).order("created_at", desc=True).execute()
    return r.data or []

@app.post("/scripts")
async def save_script(request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    d = await request.json()
    row = {"user_id": uid, "title": d.get("title","Untitled"), "content": d.get("content",""),
           "instructions": d.get("instructions",""), "persona_id": d.get("persona_id"),
           "persona_name": d.get("persona_name",""), "niche": d.get("niche",""), "folder_id": d.get("folder_id")}
    r = sb.table("saved_scripts").insert(row).execute()
    return r.data[0] if r.data else {}

@app.patch("/scripts/{sid}")
async def update_script(sid: str, request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    d = await request.json()
    r = sb.table("saved_scripts").update(d).eq("id", sid).eq("user_id", uid).execute()
    return r.data[0] if r.data else {}

@app.delete("/scripts/{sid}")
async def delete_script(sid: str, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    sb.table("saved_scripts").delete().eq("id", sid).eq("user_id", uid).execute()
    return {"ok": True}
'''

with open("main.py", "a", encoding="utf-8") as f:
    f.write(endpoints)
print("Endpoints: OK")
print("All done.")
