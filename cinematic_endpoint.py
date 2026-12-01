"""
cinematic_endpoint.py
─────────────────────
Paste this block into main.py (after the existing imports + before if __name__ == "__main__").

It adds:
  POST /generate-cinematic   — kick off a cinematic pipeline job
  GET  /cinematic-status/{job_id}  — poll job status (uses existing get_job)
  GET  /cinematic-download/{job_id} — download final mp4

The pipeline runs as a FastAPI background task (asyncio.create_task) and
writes progress into the existing jobs.json system (set_job / get_job).
"""

# ── Add these imports at the top of main.py (if not already there) ───────────
# import asyncio
# from pathlib import Path
# import sys
# sys.path.insert(0, str(Path(__file__).parent))

# ── Paste from here into main.py ─────────────────────────────────────────────

from fastapi import Form
from fastapi.responses import FileResponse
import asyncio
from pathlib import Path
import sys

# Make sure the cinematic package is importable from main.py's directory
_BACKEND_ROOT = Path(__file__).parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from cinematic.script_writer  import write_script
from cinematic.clip_generator import generate_all_clips
from cinematic.assembler      import assemble
from cinematic.publisher      import publish_all
import fal_client as _fal_cinematic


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
    """Background task — runs the full cinematic pipeline and writes job state."""
    import uuid, tempfile

    clips_dir  = Path(f"/tmp/cinematic/{jid}/clips")
    clips_dir.mkdir(parents=True, exist_ok=True)
    output_dir = Path(OUTPUT_DIR)                   # from main.py global
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"cinematic_{jid}.mp4"

    def _prog(stage: str, pct: int):
        set_job(jid, {"status": "running", "stage": stage, "progress": pct})

    try:
        # ── 1. Script ─────────────────────────────────────────────────────────
        _prog("writing_script", 5)
        scenes = write_script(prompt, style=style, num_scenes=num_scenes)
        set_job(jid, {"scenes": scenes})

        # ── 2. Clips ──────────────────────────────────────────────────────────
        _prog("generating_clips", 15)
        # generate_all_clips is synchronous (blocking); run in executor
        loop = asyncio.get_event_loop()
        clips = await loop.run_in_executor(
            None,
            lambda: generate_all_clips(
                scenes,
                output_dir=clips_dir,
                aspect_ratio=aspect_ratio,
                use_pro=use_pro,
                reference_image_url=reference_image_url or None,
            ),
        )

        # ── 3. Assemble ───────────────────────────────────────────────────────
        _prog("assembling", 75)
        music = Path(music_path) if music_path and Path(music_path).exists() else None
        final_path = await loop.run_in_executor(
            None,
            lambda: assemble(
                clips=clips,
                scenes=scenes,
                output_path=output_path,
                aspect_ratio=aspect_ratio,
                music_path=music,
                burn_captions=burn_captions,
            ),
        )

        # ── 4. Upload for public URL ───────────────────────────────────────────
        _prog("uploading", 88)
        with open(final_path, "rb") as f:
            public_url = _fal_cinematic.upload(f, content_type="video/mp4")

        # ── 5. Publish ────────────────────────────────────────────────────────
        publish_results = {}
        if publish_to:
            _prog("publishing", 93)
            cap = caption or f"{prompt} #cinematic #mediahouz"
            publish_results = publish_all(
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

    except Exception as exc:
        import traceback
        set_job(jid, {
            "status":  "error",
            "error":   str(exc),
            "trace":   traceback.format_exc()[-2000:],
        })
        print(f"[cinematic:{jid}] ERROR: {exc}")


@app.post("/generate-cinematic")
async def generate_cinematic(
    prompt:               str  = Form(...),
    style:                str  = Form("cinematic"),
    aspect_ratio:         str  = Form("9:16"),
    num_scenes:           int  = Form(5),
    music_track:          str  = Form(""),          # key from MUSIC_TRACKS or empty
    burn_captions:        bool = Form(False),
    use_pro:              bool = Form(True),
    reference_image_url:  str  = Form(""),
    publish_to:           str  = Form(""),          # comma-separated: "instagram,tiktok"
    caption:              str  = Form(""),
):
    """
    Kick off a cinematic video pipeline.
    Returns job_id immediately; poll /cinematic-status/{job_id} for progress.
    """
    import uuid
    jid = str(uuid.uuid4())[:8]

    # Resolve music track path
    music_path = ""
    if music_track and music_track in MUSIC_TRACKS:    # MUSIC_TRACKS from main.py
        music_path = f"/app/static/music/{MUSIC_TRACKS[music_track]}"

    publish_list = [p.strip() for p in publish_to.split(",") if p.strip()]

    set_job(jid, {
        "status":   "queued",
        "stage":    "queued",
        "progress": 0,
        "prompt":   prompt,
        "type":     "cinematic",
    })

    asyncio.create_task(run_cinematic_pipeline(
        jid=jid,
        prompt=prompt,
        style=style,
        aspect_ratio=aspect_ratio,
        num_scenes=num_scenes,
        music_path=music_path,
        burn_captions=burn_captions,
        use_pro=use_pro,
        reference_image_url=reference_image_url,
        publish_to=publish_list,
        caption=caption,
    ))

    return {"job_id": jid, "status": "queued"}


@app.get("/cinematic-status/{job_id}")
async def cinematic_status(job_id: str):
    """Poll cinematic job status."""
    job = get_job(job_id)
    if not job:
        return {"error": "job not found"}
    return job


@app.get("/cinematic-download/{job_id}")
async def cinematic_download(job_id: str):
    """Download the assembled cinematic .mp4."""
    job = get_job(job_id)
    if not job:
        return {"error": "job not found"}
    if job.get("status") != "done":
        return {"error": "job not ready", "status": job.get("status")}
    output = job.get("output")
    if not output or not Path(output).exists():
        return {"error": "output file missing"}
    return FileResponse(output, media_type="video/mp4",
                        filename=f"mediahouz-cinematic-{job_id}.mp4")
