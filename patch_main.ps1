# patch_main.ps1
# Cleanly injects the cinematic pipeline routes into main.py
# Run from: C:\Users\agnie\Projects\persona-studio-backend\
# ---------------------------------------------------------------------------

$mainPath     = "C:\Users\agnie\Projects\persona-studio-backend\main.py"
$backupPath   = "C:\Users\agnie\Projects\persona-studio-backend\main.py.bak"

# ── Safety backup ────────────────────────────────────────────────────────────
Copy-Item $mainPath $backupPath -Force
Write-Host "[patch] Backup saved to main.py.bak" -ForegroundColor Cyan

# ── Read main.py ─────────────────────────────────────────────────────────────
$main = Get-Content $mainPath -Raw -Encoding UTF8

# ── Check if already patched ─────────────────────────────────────────────────
if ($main -match '/generate-cinematic') {
    Write-Host "[patch] main.py already patched. Nothing to do." -ForegroundColor Yellow
    exit 0
}

# ── The cinematic block to inject ────────────────────────────────────────────
# (clean version — no duplicate imports, uses existing app / set_job / get_job / OUTPUT_DIR / MUSIC_TRACKS globals)
$cinemaBlock = @'

# ═══════════════════════════════════════════════════════════════════════════════
# CINEMATIC PIPELINE  —  /generate-cinematic
# ═══════════════════════════════════════════════════════════════════════════════
import sys as _sys
from pathlib import Path as _Path

_BACKEND_ROOT = _Path(__file__).parent
if str(_BACKEND_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_BACKEND_ROOT))

from cinematic.script_writer  import write_script  as _cine_write_script
from cinematic.clip_generator import generate_all_clips as _cine_gen_clips
from cinematic.assembler      import assemble as _cine_assemble
from cinematic.publisher      import publish_all as _cine_publish


async def run_cinematic_pipeline(
    jid: str,
    prompt: str,
    style: str,
    aspect_ratio: str,
    num_scenes: int,
    music_path: str,
    burn_captions: bool,
    use_pro: bool,
    reference_image_url: str,
    publish_to: list,
    caption: str,
):
    import asyncio as _asyncio
    clips_dir   = _Path(f"/tmp/cinematic/{jid}/clips")
    clips_dir.mkdir(parents=True, exist_ok=True)
    output_dir  = _Path(OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"cinematic_{jid}.mp4"

    def _prog(stage, pct):
        set_job(jid, {"status": "running", "stage": stage, "progress": pct})

    try:
        _prog("writing_script", 5)
        scenes = _cine_write_script(prompt, style=style, num_scenes=num_scenes)
        set_job(jid, {"scenes": scenes})

        _prog("generating_clips", 15)
        loop = _asyncio.get_event_loop()
        clips = await loop.run_in_executor(
            None,
            lambda: _cine_gen_clips(
                scenes,
                output_dir=clips_dir,
                aspect_ratio=aspect_ratio,
                use_pro=use_pro,
                reference_image_url=reference_image_url or None,
            ),
        )

        _prog("assembling", 75)
        music = _Path(music_path) if music_path and _Path(music_path).exists() else None
        final_path = await loop.run_in_executor(
            None,
            lambda: _cine_assemble(
                clips=clips,
                scenes=scenes,
                output_path=output_path,
                aspect_ratio=aspect_ratio,
                music_path=music,
                burn_captions=burn_captions,
            ),
        )

        _prog("uploading", 88)
        with open(final_path, "rb") as _f:
            public_url = fal_client.upload(_f, content_type="video/mp4")

        publish_results = {}
        if publish_to:
            _prog("publishing", 93)
            cap = caption or f"{prompt} #cinematic #mediahouz"
            publish_results = _cine_publish(
                video_path=final_path,
                caption=cap,
                title=prompt[:100],
                video_public_url=public_url,
                platforms=publish_to,
            )

        set_job(jid, {
            "status":     "done",
            "stage":      "complete",
            "progress":   100,
            "output":     str(final_path),
            "output_url": public_url,
            "scenes":     scenes,
            "published":  publish_results,
        })

    except Exception as _exc:
        import traceback as _tb
        set_job(jid, {
            "status": "error",
            "error":  str(_exc),
            "trace":  _tb.format_exc()[-2000:],
        })
        print(f"[cinematic:{jid}] ERROR: {_exc}")


@app.post("/generate-cinematic")
async def generate_cinematic(
    prompt:              str  = Form(...),
    style:               str  = Form("cinematic"),
    aspect_ratio:        str  = Form("9:16"),
    num_scenes:          int  = Form(5),
    music_track:         str  = Form(""),
    burn_captions:       bool = Form(False),
    use_pro:             bool = Form(True),
    reference_image_url: str  = Form(""),
    publish_to:          str  = Form(""),
    caption:             str  = Form(""),
):
    import uuid as _uuid
    jid = str(_uuid.uuid4())[:8]
    music_path = ""
    if music_track and music_track in MUSIC_TRACKS:
        music_path = f"/app/static/music/{MUSIC_TRACKS[music_track]}"
    publish_list = [p.strip() for p in publish_to.split(",") if p.strip()]
    set_job(jid, {"status": "queued", "stage": "queued", "progress": 0,
                  "prompt": prompt, "type": "cinematic"})
    import asyncio as _asyncio2
    _asyncio2.create_task(run_cinematic_pipeline(
        jid=jid, prompt=prompt, style=style, aspect_ratio=aspect_ratio,
        num_scenes=num_scenes, music_path=music_path, burn_captions=burn_captions,
        use_pro=use_pro, reference_image_url=reference_image_url,
        publish_to=publish_list, caption=caption,
    ))
    return {"job_id": jid, "status": "queued"}


@app.get("/cinematic-status/{job_id}")
async def cinematic_status(job_id: str):
    job = get_job(job_id)
    return job if job else {"error": "job not found"}


@app.get("/cinematic-download/{job_id}")
async def cinematic_download(job_id: str):
    from fastapi.responses import FileResponse as _FR
    job = get_job(job_id)
    if not job:                                return {"error": "job not found"}
    if job.get("status") != "done":            return {"error": "not ready", "status": job.get("status")}
    out = job.get("output")
    if not out or not _Path(out).exists():     return {"error": "output file missing"}
    return _FR(out, media_type="video/mp4", filename=f"mediahouz-cinematic-{job_id}.mp4")

# ═══════════════════════════════════════════════════════════════════════════════
# END CINEMATIC PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

'@

# ── Inject before the last if __name__ == "__main__": block ──────────────────
# Use a regex that matches the final if __name__ line
$pattern = '(\r?\nif __name__\s*==\s*"__main__")'
$patched = [regex]::Replace($main, $pattern, "`n$cinemaBlock`$1")

if ($patched -eq $main) {
    Write-Host "[patch] WARNING: Could not find 'if __name__' anchor. Appending to end of file." -ForegroundColor Yellow
    $patched = $main + "`n" + $cinemaBlock
}

# ── Write patched file ───────────────────────────────────────────────────────
Set-Content $mainPath $patched -Encoding UTF8
Write-Host "[patch] main.py patched successfully." -ForegroundColor Green

# ── Verify ───────────────────────────────────────────────────────────────────
$check = Select-String -Path $mainPath -Pattern "generate-cinematic"
if ($check) {
    Write-Host "[patch] Verified: /generate-cinematic route found in main.py" -ForegroundColor Green
    $check | ForEach-Object { Write-Host "  Line $($_.LineNumber): $($_.Line.Trim())" -ForegroundColor DarkGray }
} else {
    Write-Host "[patch] ERROR: Route not found after patch — check main.py.bak to restore." -ForegroundColor Red
}

Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. python main.py   (or restart Railway deploy)" -ForegroundColor White
Write-Host "  2. python run_cinematic.py --prompt `"your prompt here`" --standard" -ForegroundColor White
