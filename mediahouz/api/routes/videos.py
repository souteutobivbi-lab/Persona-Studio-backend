"""
api/routes/videos.py
Video generation — starts pipeline in a background thread, streams status via polling.
"""
from __future__ import annotations
import json
import os
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import Video, Script, get_session
from ..auth import User, get_current_user

router = APIRouter(prefix="/api/videos", tags=["videos"])

# Root of the persona-studio-backend project
PIPELINE_ROOT = Path(os.getenv("PIPELINE_ROOT", Path(__file__).parents[3]))
OUTPUT_DIR    = Path(os.getenv("OUTPUT_DIR", PIPELINE_ROOT / "outputs"))
SKILL_DIR     = Path(os.getenv("SKILL_DIR",  PIPELINE_ROOT))


# ── HELPERS ─────────────────────────────────────────────────────────────────

def _get_pipeline():
    """Import the pipeline from the backend project."""
    if str(PIPELINE_ROOT) not in sys.path:
        sys.path.insert(0, str(PIPELINE_ROOT))
        sys.path.insert(0, str(PIPELINE_ROOT / "cinematic"))
    from clip_generator import generate_all_clips
    return generate_all_clips


def _credit_cost(model: str, num_scenes: int, seconds_per_scene: int = 5) -> int:
    """1 credit ≈ $0.01. Rough conversion from price_per_sec."""
    price_map = {
        "minimax-turbo": 0.03, "minimax-h3": 0.04, "seedance": 0.05,
        "kling-v3": 0.08, "veo-3.1": 0.40, "veo-3.1-lite": 0.05,
        "wan-3.0": 0.20, "runway-gen4": 0.07, "luma-ray3": 0.08,
    }
    pps = price_map.get(model, 0.08)
    return max(1, round(pps * seconds_per_scene * num_scenes / 0.01))


# ── BACKGROUND JOB ──────────────────────────────────────────────────────────

def _run_generation(video_id: int, scenes: list, model: str, aspect_ratio: str):
    """Run in a thread — updates video status in DB as it progresses."""
    from sqlmodel import Session as _Sess
    from ..db import engine

    out_dir = OUTPUT_DIR / f"video_{video_id}"
    out_dir.mkdir(parents=True, exist_ok=True)

    def _update(**kwargs):
        with _Sess(engine) as s:
            v = s.get(Video, video_id)
            if v:
                for k, val in kwargs.items():
                    setattr(v, k, val)
                s.add(v); s.commit()

    _update(status="generating", progress=5)

    try:
        generate_all_clips = _get_pipeline()
        clip_paths = []

        for i, scene in enumerate(scenes):
            _update(current_scene=i, progress=10 + int(80 * i / len(scenes)))
            clip = generate_all_clips(
                scenes=[scene],
                output_dir=out_dir,
                model=model,
                aspect_ratio=aspect_ratio,
            )
            clip_paths.extend(clip)

        # Assemble with ffmpeg
        concat_file = out_dir / "concat.txt"
        concat_file.write_text("\n".join(f"file '{p}'" for p in clip_paths))
        final = out_dir / "final.mp4"
        os.system(f'ffmpeg -y -f concat -safe 0 -i "{concat_file}" -c copy "{final}" -loglevel error')

        total_secs = sum(int(s.get("duration", 5)) for s in scenes)
        _update(
            status="done", progress=100,
            output_path=str(final),
            duration_sec=total_secs,
            finished_at=datetime.utcnow(),
            credits_used=_credit_cost(model, len(scenes)),
        )

    except Exception as exc:
        _update(status="failed", error=str(exc), finished_at=datetime.utcnow())


# ── ROUTES ───────────────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    title:        str
    niche:        str
    model:        str           = "kling-v3"
    visual_style: str           = "Cinematic Gold"
    aspect_ratio: str           = "9:16"
    script_id:    Optional[int] = None
    persona_id:   Optional[int] = None
    # If no saved script — generate on the fly:
    skill_sheet:  Optional[str] = None
    location:     Optional[str] = None
    situation:    Optional[str] = None


@router.post("")
def start_generation(
    body: GenerateRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    # Resolve scenes
    scenes = []

    if body.script_id:
        script = session.get(Script, body.script_id)
        if not script or script.user_id != user.id:
            raise HTTPException(404, "Script not found")
        scenes = json.loads(script.scenes_json)

    elif body.skill_sheet:
        # Generate script on the fly
        sheet_path = SKILL_DIR / body.skill_sheet
        if not sheet_path.exists():
            raise HTTPException(400, f"Skill sheet not found: {body.skill_sheet}")
        if str(PIPELINE_ROOT) not in sys.path:
            sys.path.insert(0, str(PIPELINE_ROOT))
            sys.path.insert(0, str(PIPELINE_ROOT / "cinematic"))

        mode = "comedy" if "comedy" in body.skill_sheet else "cinematic"
        if mode == "comedy":
            from comedy_script_writer import write_comedy_script
            scenes = write_comedy_script(sheet_path, situation=body.situation or "")
        else:
            from skill_script_writer import write_skill_script
            scenes = write_skill_script(sheet_path, location=body.location or "")
    else:
        raise HTTPException(400, "Provide either script_id or skill_sheet")

    # Deduct credits
    cost = _credit_cost(body.model, len(scenes))
    if user.credits < cost:
        raise HTTPException(402, f"Not enough credits. Need {cost}, have {user.credits}.")
    user.credits -= cost
    session.add(user); session.commit()

    # Create video record
    video = Video(
        user_id=user.id,
        script_id=body.script_id,
        persona_id=body.persona_id,
        title=body.title,
        niche=body.niche,
        model=body.model,
        visual_style=body.visual_style,
        aspect_ratio=body.aspect_ratio,
        total_scenes=len(scenes),
        credits_used=cost,
    )
    session.add(video); session.commit(); session.refresh(video)

    # Fire background generation
    thread = threading.Thread(
        target=_run_generation,
        args=(video.id, scenes, body.model, body.aspect_ratio),
        daemon=True,
    )
    thread.start()

    return {"video_id": video.id, "status": "generating", "credits_deducted": cost}


@router.get("/{video_id}/status")
def video_status(video_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    video = session.get(Video, video_id)
    if not video or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    return {
        "video_id":     video.id,
        "status":       video.status,
        "progress":     video.progress,
        "current_scene": video.current_scene,
        "total_scenes": video.total_scenes,
        "output_path":  video.output_path,
        "duration_sec": video.duration_sec,
        "error":        video.error,
        "created_at":   video.created_at,
        "finished_at":  video.finished_at,
    }


@router.get("")
def list_videos(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    videos = session.exec(select(Video).where(Video.user_id == user.id).order_by(Video.created_at.desc())).all()
    return [
        {
            "video_id":    v.id,
            "title":       v.title,
            "niche":       v.niche,
            "model":       v.model,
            "visual_style": v.visual_style,
            "status":      v.status,
            "progress":    v.progress,
            "duration_sec": v.duration_sec,
            "credits_used": v.credits_used,
            "created_at":  v.created_at,
        }
        for v in videos
    ]


@router.delete("/{video_id}")
def delete_video(video_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    video = session.get(Video, video_id)
    if not video or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    if video.output_path and Path(video.output_path).exists():
        Path(video.output_path).unlink(missing_ok=True)
    session.delete(video); session.commit()
    return {"deleted": video_id}
