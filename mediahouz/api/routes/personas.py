"""
api/routes/personas.py
Create, list, update, delete personas.
Supports uploading character reference images stored in R2 alongside the persona's
Replicate LoRA weights URL — trained once, used every scene of every video.
"""
from __future__ import annotations
import json
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Optional

import boto3
import httpx
from botocore.config import Config
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import Persona, get_session
from ..auth import User, get_current_user

router = APIRouter(prefix="/api/personas", tags=["personas"])

# ── ElevenLabs voices ─────────────────────────────────────────────────────────
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_KEY", os.getenv("ELEVENLABS_API_KEY", ""))

CURATED_VOICES = [
    {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Sarah",    "accent": "American",      "gender": "Female", "description": "Calm, warm narration"},
    {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel",   "accent": "American",      "gender": "Female", "description": "Clear, professional"},
    {"voice_id": "AZnzlk1XvdvUeBnXmlld", "name": "Domi",     "accent": "American",      "gender": "Female", "description": "Strong, confident"},
    {"voice_id": "cgSgspJ2msm6clMCkdW9", "name": "Jessica",  "accent": "American",      "gender": "Female", "description": "Expressive, forward"},
    {"voice_id": "XB0fDUnXU5powFXDhCwa", "name": "Charlotte","accent": "British",       "gender": "Female", "description": "Warm, seductive"},
    {"voice_id": "MF3mGyEYCl7XYWbV9V6O", "name": "Elli",     "accent": "American",      "gender": "Female", "description": "Emotional, youthful"},
    {"voice_id": "TxGEqnHWrfWFTfGW9XjX", "name": "Josh",     "accent": "American",      "gender": "Male",   "description": "Deep, powerful"},
    {"voice_id": "VR6AewLTigWG4xSOukaG", "name": "Arnold",   "accent": "American",      "gender": "Male",   "description": "Authoritative, crisp"},
    {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam",     "accent": "American",      "gender": "Male",   "description": "Narrative, serious"},
    {"voice_id": "onwK4e9ZLuTAKqWW03F9", "name": "Daniel",   "accent": "British",       "gender": "Male",   "description": "Authoritative, news"},
    {"voice_id": "N2lVS1w4EtoT3dr4eOWO", "name": "Callum",  "accent": "Transatlantic", "gender": "Male",   "description": "Grounded, intense"},
    {"voice_id": "iP95p4xoKVk53GoZ742B", "name": "Chris",    "accent": "American",      "gender": "Male",   "description": "Casual, friendly"},
    {"voice_id": "nPczCjzI2devNBz1zQrb", "name": "Brian",    "accent": "American",      "gender": "Male",   "description": "Deep, natural"},
]

MAX_REF_IMAGES = 25
MIN_TRAIN_IMAGES = 10   # fewer photos = the LoRA copies clothes/hair instead of the face

# ── Replicate LoRA training ───────────────────────────────────────────────────
REPLICATE_API_TOKEN  = os.getenv("REPLICATE_API_TOKEN", "")
REPLICATE_OWNER      = os.getenv("REPLICATE_OWNER", "")  # your Replicate username/org
FLUX_TRAINER_VERSION = "ostris/flux-dev-lora-trainer:b6af14222e6bd9be257cbc1ea4afda3cd0503e1133083f7abb5d4651d4613825"

# ── Column-type safety ────────────────────────────────────────────────────────
# On the live Postgres database some of the persona list columns are real arrays, while the model
# declares them as text. Writing the text default "[]" into an array column fails with
# '"[" must introduce explicitly-specified array dimensions', so detect it and write what the column wants.
_ARRAY_COLS: Optional[set] = None


def _array_cols() -> set:
    global _ARRAY_COLS
    if _ARRAY_COLS is None:
        try:
            from sqlalchemy import inspect as _sa_inspect
            from sqlalchemy.dialects.postgresql import ARRAY
            from ..db import engine
            cols = _sa_inspect(engine).get_columns("persona")
            _ARRAY_COLS = {c["name"] for c in cols if isinstance(c["type"], ARRAY)}
        except Exception:
            _ARRAY_COLS = set()
    return _ARRAY_COLS


def _list_value(column: str, items: list):
    """A python list for array columns, a JSON string for text columns."""
    return list(items) if column in _array_cols() else json.dumps(list(items))


# ── R2 helpers (reuse same config as videos.py) ──────────────────────────────
R2_ACCOUNT_ID        = os.getenv("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID     = os.getenv("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET_NAME       = os.getenv("R2_BUCKET_NAME", "mediahouz-videos")
R2_PUBLIC_URL        = os.getenv("R2_PUBLIC_URL", "")


def _r2_client():
    return boto3.client(
        "s3",
        endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        config=Config(signature_version="s3v4"),
        region_name="auto",
    )


def _upload_image_to_r2(data: bytes, filename: str, persona_id: int) -> str:
    """Upload a reference image to R2 and return its public URL."""
    if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
        return ""
    ext = Path(filename).suffix or ".jpg"
    key = f"personas/{persona_id}/refs/{uuid.uuid4().hex}{ext}"
    client = _r2_client()
    client.put_object(
        Bucket=R2_BUCKET_NAME,
        Key=key,
        Body=data,
        ContentType="image/jpeg",
    )
    if R2_PUBLIC_URL:
        return f"{R2_PUBLIC_URL.rstrip('/')}/{key}"
    return f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com/{R2_BUCKET_NAME}/{key}"


# ── Schemas ───────────────────────────────────────────────────────────────────

class PersonaCreate(BaseModel):
    name:               str
    niche:              str
    audience:           str
    voice_tone:         str
    lora_style:         str = "Cinematic Gold"
    lora_weights_url:   str = ""
    elevenlabs_voice_id: str = ""
    signature_situations: list[str] = []
    recurring_prop:     str = ""
    avatar_color:       str = "linear-gradient(135deg,#9b59b6,#6c3483)"
    character_description: str = ""   # e.g. "a man" / "a Black woman in her 30s" - sent with every image prompt


class PersonaUpdate(BaseModel):
    name:               Optional[str] = None
    niche:              Optional[str] = None
    audience:           Optional[str] = None
    voice_tone:         Optional[str] = None
    lora_style:         Optional[str] = None
    lora_weights_url:   Optional[str] = None
    elevenlabs_voice_id: Optional[str] = None
    signature_situations: Optional[list[str]] = None
    recurring_prop:     Optional[str] = None
    character_description: Optional[str] = None


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("")
def create_persona(body: PersonaCreate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = Persona(
        user_id=user.id,
        name=body.name,
        niche=body.niche,
        audience=body.audience,
        voice_tone=body.voice_tone,
        lora_style=body.lora_style,
        # only a real weights link counts; a Replicate-style name here would block training and break image generation
        lora_weights_url=body.lora_weights_url.strip() if body.lora_weights_url.strip().startswith("http") else "",
        elevenlabs_voice_id=body.elevenlabs_voice_id,
        signature_situations=json.dumps(body.signature_situations),
        recurring_prop=body.recurring_prop,
        avatar_color=body.avatar_color,
        character_description=(body.character_description or "").strip()[:300],
        ref_image_urls=_list_value("ref_image_urls", []),
        lora_ref_imgs=_list_value("lora_ref_imgs", []),
    )
    session.add(p); session.commit(); session.refresh(p)
    return _fmt(p)


@router.post("/{pid}/character-images")
async def upload_character_images(
    pid: int,
    files: list[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Upload 2–25 reference images for a persona (15–25 varied photos train the best LoRA)."""
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    if len(files) < 2 or len(files) > MAX_REF_IMAGES:
        raise HTTPException(400, f"Upload 2 to {MAX_REF_IMAGES} reference images")

    urls = []
    for f in files:
        data = await f.read()
        url = _upload_image_to_r2(data, f.filename or "ref.jpg", pid)
        if url:
            urls.append(url)

    if not urls:
        raise HTTPException(500, "Image upload failed — R2 not configured")

    # Store reference image URLs — used alongside the persona's LoRA weights
    # for consistent face+body generation via Replicate Flux Dev LoRA.
    p.ref_image_urls = _list_value("ref_image_urls", urls)
    p.character_sheet_status = "ready"
    session.add(p); session.commit()

    return {
        "uploaded": len(urls),
        "urls": urls,
        "character_sheet_status": p.character_sheet_status,
    }


@router.get("/{pid}/character-sheet-status")
def character_sheet_status(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    return {
        "character_sheet_job_id": p.character_sheet_job_id,
        "character_sheet_status": p.character_sheet_status,
        "ref_image_urls": p.ref_image_urls if isinstance(p.ref_image_urls, list) else json.loads(p.ref_image_urls or "[]"),
    }


@router.get("")
def list_personas(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    ps = session.exec(select(Persona).where(Persona.user_id == user.id)).all()
    return [_fmt(p) for p in ps]


# NOTE: /voices must be declared BEFORE /{pid} so FastAPI doesn't try to cast "voices" as an int.
@router.get("/voices")
def list_voices():
    """Return ElevenLabs voices — account voices + shared library, with preview URLs."""
    result = []

    if ELEVENLABS_API_KEY:
        # 1. Account voices (cloned + subscribed)
        try:
            resp = httpx.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": ELEVENLABS_API_KEY},
                timeout=10,
            )
            if resp.status_code == 200:
                for v in resp.json().get("voices", []):
                    result.append({
                        "voice_id":    v["voice_id"],
                        "name":        v["name"],
                        "accent":      v.get("labels", {}).get("accent", ""),
                        "gender":      v.get("labels", {}).get("gender", "").capitalize(),
                        "description": v.get("labels", {}).get("description", ""),
                        "preview_url": v.get("preview_url", ""),
                        "category":    v.get("category", "premade"),
                    })
        except Exception:
            pass

        # 2. Shared voices library (up to 100, sort by usage)
        if len(result) < 20:
            try:
                shared = httpx.get(
                    "https://api.elevenlabs.io/v1/shared-voices?page_size=100&sort=usage_character_count_1y",
                    headers={"xi-api-key": ELEVENLABS_API_KEY},
                    timeout=10,
                )
                if shared.status_code == 200:
                    seen = {v["voice_id"] for v in result}
                    for v in shared.json().get("voices", []):
                        if v["voice_id"] not in seen:
                            result.append({
                                "voice_id":    v["voice_id"],
                                "name":        v["name"],
                                "accent":      v.get("labels", {}).get("accent", ""),
                                "gender":      v.get("labels", {}).get("gender", "").capitalize(),
                                "description": v.get("labels", {}).get("description", ""),
                                "preview_url": v.get("preview_url", ""),
                                "category":    "shared",
                            })
            except Exception:
                pass

    # Fallback to curated list if API unavailable
    if not result:
        return [
            {**v, "preview_url": f"/api/personas/voices/{v['voice_id']}/sample"}
            for v in CURATED_VOICES
        ]

    return result


@router.get("/voices/status")
def voices_status(user: User = Depends(get_current_user)):
    """Tell the Voices page whether the server's ElevenLabs key can list this account's voices."""
    if not ELEVENLABS_API_KEY:
        return {"configured": False, "can_list": False, "message": "No ElevenLabs key is set on the server."}
    try:
        r = httpx.get("https://api.elevenlabs.io/v1/voices",
                      headers={"xi-api-key": ELEVENLABS_API_KEY}, timeout=10)
    except Exception as exc:
        return {"configured": True, "can_list": False, "message": f"Could not reach ElevenLabs: {exc}"}
    if r.status_code == 200:
        return {"configured": True, "can_list": True, "message": "", "count": len(r.json().get("voices", []))}
    msg = ""
    try:
        d = r.json().get("detail")
        msg = d.get("message", "") if isinstance(d, dict) else str(d or "")
    except Exception:
        pass
    return {"configured": True, "can_list": False, "message": msg or f"ElevenLabs answered {r.status_code}."}


@router.get("/voices/{voice_id}/sample")
def voice_sample(voice_id: str):
    """
    Proxy a voice preview to avoid browser CORS restrictions.
    1. Try the ElevenLabs stored preview_url (fast, no TTS cost).
    2. Fall back to on-demand TTS if no preview URL is known.
    """
    from fastapi.responses import Response
    if not ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs API key not configured")

    # Step 1: fetch voice details to get preview_url
    detail = httpx.get(
        f"https://api.elevenlabs.io/v1/voices/{voice_id}",
        headers={"xi-api-key": ELEVENLABS_API_KEY},
        timeout=10,
    )
    preview_url = ""
    if detail.status_code == 200:
        preview_url = detail.json().get("preview_url", "")

    if preview_url:
        # Proxy the CDN audio — no CORS issue since request is server-side
        cdn = httpx.get(preview_url, timeout=15, follow_redirects=True)
        if cdn.status_code == 200:
            return Response(
                content=cdn.content,
                media_type=cdn.headers.get("content-type", "audio/mpeg"),
                headers={"Cache-Control": "public, max-age=86400"},
            )

    # Step 2: generate via TTS
    sample_text = "Hey, this is what I sound like. I can bring your script to life."
    tts = httpx.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json={"text": sample_text, "model_id": "eleven_turbo_v2",
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
        timeout=25,
    )
    if tts.status_code != 200:
        raise HTTPException(502, "Could not generate voice sample")
    return Response(content=tts.content, media_type="audio/mpeg",
                    headers={"Cache-Control": "public, max-age=3600"})


ALLOWED_TTS_MODELS = {"eleven_turbo_v2", "eleven_multilingual_v2"}
MAX_TTS_CHARS = 5000


def _clamp(value, lo, hi, default):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


@router.post("/voices/tts")
async def text_to_speech(body: dict, user: User = Depends(get_current_user)):
    """Convert script text to speech with a chosen ElevenLabs voice. Returns audio/mpeg.
    Optional body fields: model_id, stability (0-1), similarity_boost (0-1), speed (0.7-1.2)."""
    from fastapi.responses import Response
    if not ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs API key not configured")
    voice_id = body.get("voice_id", "")
    text     = body.get("text", "").strip()
    if not voice_id or not text:
        raise HTTPException(422, "voice_id and text are required")
    if len(text) > MAX_TTS_CHARS:
        raise HTTPException(422, f"Script is too long ({len(text)} characters). The limit is {MAX_TTS_CHARS}.")
    model_id = body.get("model_id") or "eleven_turbo_v2"
    if model_id not in ALLOWED_TTS_MODELS:
        raise HTTPException(422, "Unknown model.")
    settings = {
        "stability":        _clamp(body.get("stability"), 0.0, 1.0, 0.5),
        "similarity_boost": _clamp(body.get("similarity_boost"), 0.0, 1.0, 0.75),
    }
    speed = _clamp(body.get("speed"), 0.7, 1.2, 1.0)
    if abs(speed - 1.0) > 0.001:
        settings["speed"] = speed
    resp = httpx.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json={"text": text, "model_id": model_id, "voice_settings": settings},
        timeout=120,
    )
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, f"ElevenLabs TTS error: {resp.text[:300]}")
    return Response(content=resp.content, media_type="audio/mpeg",
                    headers={"Cache-Control": "no-store"})


@router.delete("/voices/{voice_id}")
def delete_voice(voice_id: str, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """Delete a cloned voice from ElevenLabs, and clear it from this user's personas that use it."""
    if not ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs API key not configured")
    headers = {"xi-api-key": ELEVENLABS_API_KEY}
    detail = httpx.get(f"https://api.elevenlabs.io/v1/voices/{voice_id}", headers=headers, timeout=10)
    if detail.status_code == 404:
        raise HTTPException(404, "That voice no longer exists on ElevenLabs.")
    if detail.status_code != 200:
        raise HTTPException(detail.status_code, detail.text[:300])
    if detail.json().get("category", "") not in ("cloned", "generated"):
        raise HTTPException(400, "Only cloned voices can be deleted here.")
    resp = httpx.delete(f"https://api.elevenlabs.io/v1/voices/{voice_id}", headers=headers, timeout=20)
    if resp.status_code not in (200, 204):
        raise HTTPException(resp.status_code, resp.text[:300])
    cleared = 0
    for p in session.exec(select(Persona).where(Persona.user_id == user.id,
                                                Persona.elevenlabs_voice_id == voice_id)).all():
        p.elevenlabs_voice_id = ""
        session.add(p)
        cleared += 1
    if cleared:
        session.commit()
    return {"deleted": voice_id, "personas_cleared": cleared}


MAX_CLEAN_BYTES   = 50 * 1024 * 1024
MAX_CLEAN_SECONDS = 600


def _probe_seconds(path: str) -> float:
    import subprocess
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path], capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip() or 0)
    except Exception:
        return 0.0


def _quick_clean(data: bytes, filename: str) -> bytes:
    """Free, local noise reduction with ffmpeg: rumble filter + spectral noise reduction. Returns MP3 bytes."""
    import subprocess, tempfile, os
    suffix = os.path.splitext(filename or "")[1] or ".audio"
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in" + suffix), os.path.join(d, "out.mp3")
        with open(src, "wb") as f:
            f.write(data)
        if _probe_seconds(src) > MAX_CLEAN_SECONDS:
            raise HTTPException(422, f"Audio is longer than {MAX_CLEAN_SECONDS // 60} minutes. Trim it first.")
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", src, "-vn", "-af", "highpass=f=80,afftdn=nr=20:nf=-30",
             "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-q:a", "2", out, "-loglevel", "error"],
            capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not os.path.exists(out):
            raise HTTPException(422, f"Could not process that file: {r.stderr[-200:]}")
        with open(out, "rb") as f:
            return f.read()


def _isolate_audio(data: bytes, filename: str) -> bytes:
    """ElevenLabs Voice Isolator (costs 1,000 credits per minute of audio). Returns the cleaned audio bytes."""
    import tempfile, os
    if not ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs API key not configured")
    suffix = os.path.splitext(filename or "")[1] or ".audio"
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in" + suffix)
        with open(src, "wb") as f:
            f.write(data)
        if _probe_seconds(src) > MAX_CLEAN_SECONDS:
            raise HTTPException(422, f"Audio is longer than {MAX_CLEAN_SECONDS // 60} minutes. Trim it first.")
    resp = httpx.post(
        "https://api.elevenlabs.io/v1/audio-isolation",
        headers={"xi-api-key": ELEVENLABS_API_KEY},
        files={"audio": (filename or "audio", data, "application/octet-stream")},
        timeout=300,
    )
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, f"ElevenLabs noise removal error: {resp.text[:300]}")
    return resp.content


@router.post("/voices/clean")
async def clean_audio(
    file: UploadFile = File(...),
    mode: str = Form("quick"),
    user: User = Depends(get_current_user),
):
    """Remove background noise from an uploaded recording. mode: 'quick' (free, ffmpeg) or 'studio' (ElevenLabs, paid)."""
    from fastapi.responses import Response
    data = await file.read()
    if not data:
        raise HTTPException(422, "The file is empty.")
    if len(data) > MAX_CLEAN_BYTES:
        raise HTTPException(413, "File is too large. The limit is 50 MB.")
    if mode == "studio":
        out = _isolate_audio(data, file.filename or "audio")
        media = "audio/mpeg"
    elif mode == "quick":
        out = _quick_clean(data, file.filename or "audio")
        media = "audio/mpeg"
    else:
        raise HTTPException(422, "mode must be 'quick' or 'studio'.")
    return Response(content=out, media_type=media, headers={"Cache-Control": "no-store"})


@router.post("/voices/clone")
async def clone_voice(
    name: str = Form(...),
    description: str = Form(""),
    files: list[UploadFile] = File(...),
    clean: bool = Form(False),
    user: User = Depends(get_current_user),
):
    """Clone a voice from uploaded audio files using ElevenLabs IVC."""
    if not ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs API key not configured")

    file_tuples = []
    for f in files:
        data = await f.read()
        if clean:
            data = _isolate_audio(data, f.filename or 'audio')
        file_tuples.append(("files", (f.filename, data, f.content_type or "audio/mpeg")))

    resp = httpx.post(
        "https://api.elevenlabs.io/v1/voices/add",
        headers={"xi-api-key": ELEVENLABS_API_KEY},
        data={"name": name, "description": description},
        files=file_tuples,
        timeout=60,
    )
    if resp.status_code not in (200, 201):
        raise HTTPException(resp.status_code, resp.text)

    result = resp.json()
    voice_id = result.get("voice_id", "")

    # Fetch the new voice's details so we can return preview_url etc.
    detail_resp = httpx.get(
        f"https://api.elevenlabs.io/v1/voices/{voice_id}",
        headers={"xi-api-key": ELEVENLABS_API_KEY},
        timeout=10,
    )
    v = detail_resp.json() if detail_resp.status_code == 200 else {}
    return {
        "voice_id":    voice_id,
        "name":        v.get("name", name),
        "accent":      v.get("labels", {}).get("accent", "Custom"),
        "gender":      v.get("labels", {}).get("gender", "").capitalize(),
        "description": description or v.get("labels", {}).get("description", "Cloned voice"),
        "preview_url": v.get("preview_url", ""),
        "category":    "cloned",
    }


@router.get("/{pid}")
def get_persona(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    return _fmt(p)


@router.patch("/{pid}")
def update_persona(pid: int, body: PersonaUpdate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    for field, val in body.dict(exclude_none=True).items():
        if field == "signature_situations":
            setattr(p, field, json.dumps(val))
        else:
            setattr(p, field, val)
    session.add(p); session.commit()
    return _fmt(p)


@router.delete("/{pid}")
def delete_persona(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    session.delete(p); session.commit()
    return {"deleted": pid}


def _fmt(p: Persona) -> dict:
    return {
        "persona_id":          p.id,
        "name":                p.name,
        "niche":               p.niche,
        "audience":            p.audience,
        "voice_tone":          p.voice_tone,
        "lora_style":          p.lora_style,
        "lora_weights_url":    getattr(p, "lora_weights_url", ""),
        "elevenlabs_voice_id": getattr(p, "elevenlabs_voice_id", ""),
        "lora_training_status": getattr(p, "lora_training_status", "none"),
        "lora_training_id":    getattr(p, "lora_training_id", ""),
        "lora_trigger_word":   getattr(p, "lora_trigger_word", "") or "",
        "character_description": getattr(p, "character_description", "") or "",
        "signature_situations": p.signature_situations if isinstance(p.signature_situations, list) else json.loads(p.signature_situations or "[]"),
        "recurring_prop":      p.recurring_prop,
        "avatar_color":        p.avatar_color,
        "ref_image_urls":      p.ref_image_urls if isinstance(p.ref_image_urls, list) else json.loads(p.ref_image_urls or "[]"),
        "character_sheet_job_id": p.character_sheet_job_id,
        "character_sheet_status": p.character_sheet_status,
        "created_at":          p.created_at,
    }


# ── Voices ────────────────────────────────────────────────────────────────────

# ── LoRA training ─────────────────────────────────────────────────────────────

def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", text.lower()).strip("-")


def _run_lora_training(persona_id: int, ref_urls: list, trigger_word: str, subject: str):
    """Background: zip photos with captions -> train on fal (same host that generates) -> store weights permanently."""
    import io, zipfile, tempfile
    import fal_client as _fal
    from sqlmodel import Session as _Sess
    from ..db import engine

    def _update(**kwargs):
        with _Sess(engine) as s:
            p = s.get(Persona, persona_id)
            if p:
                for k, v in kwargs.items():
                    setattr(p, k, v)
                s.add(p); s.commit()

    try:
        # 1. Download photos and write one caption per photo: "<trigger>, <who>"
        #    Keep captions short and free of clothing/background words so the LoRA learns the face.
        caption = f"{trigger_word}, {subject}"
        buf = io.BytesIO()
        n = 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, url in enumerate(ref_urls):
                try:
                    r = httpx.get(url, timeout=30, follow_redirects=True)
                    r.raise_for_status()
                    ext = url.rsplit(".", 1)[-1].split("?")[0][:4].lower()
                    if ext not in ("jpg", "jpeg", "png", "webp"):
                        ext = "jpg"
                    zf.writestr(f"image_{i:02d}.{ext}", r.content)
                    zf.writestr(f"image_{i:02d}.txt", caption)
                    n += 1
                except Exception:
                    pass
        if n < MIN_TRAIN_IMAGES:
            raise ValueError(f"only {n} photos could be downloaded")

        # 2. Upload zip to fal and train
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
            tf.write(buf.getvalue()); zip_path = tf.name
        zip_url = _fal.upload_file(zip_path)
        os.unlink(zip_path)

        _update(lora_training_status="training")
        result = _fal.subscribe("fal-ai/flux-lora-fast-training", arguments={
            "images_data_url":      zip_url,
            "trigger_word":         trigger_word,
            "steps":                1000,
            "learning_rate":        4e-4,
            "batch_size":           1,
            "resolution":           "512,768,1024",
            "caption_dropout_rate": 0.05,
            "is_style":             False,
        })
        lora_file = result.get("diffusers_lora_file") or {}
        lora_url  = lora_file.get("url") if isinstance(lora_file, dict) else lora_file
        if not lora_url:
            raise ValueError(f"training returned no weights: {result}")

        # 3. Keep a permanent copy in R2 so the LoRA never depends on a fal link
        final_url = lora_url
        try:
            data = httpx.get(lora_url, timeout=120, follow_redirects=True).content
            key = f"personas/{persona_id}/{trigger_word}.safetensors"
            _r2_client().put_object(Bucket=R2_BUCKET_NAME, Key=key, Body=data,
                                    ContentType="application/octet-stream")
            if R2_PUBLIC_URL:
                final_url = f"{R2_PUBLIC_URL.rstrip('/')}/{key}"
        except Exception:
            pass  # fall back to the fal URL

        _update(lora_weights_url=final_url, lora_trigger_word=trigger_word, lora_training_status="ready")

    except Exception as e:
        print(f"[lora-train] persona {persona_id} failed: {e}")
        _update(lora_training_status="failed")


@router.post("/{pid}/train-lora")
def start_lora_training(
    pid: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Train a Flux LoRA on fal from this persona's reference photos (same host that generates images)."""
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")

    ref_urls = p.ref_image_urls if isinstance(p.ref_image_urls, list) else json.loads(p.ref_image_urls or "[]")
    if len(ref_urls) < MIN_TRAIN_IMAGES:
        raise HTTPException(400, f"Upload at least {MIN_TRAIN_IMAGES} photos (15-25 varied ones is best) before training")
    if not os.getenv("FAL_KEY"):
        raise HTTPException(503, "FAL_KEY not configured")
    if p.lora_training_status == "training":
        raise HTTPException(409, "Training already running")
    if p.character_sheet_status == "generating":
        raise HTTPException(409, "Training images are still being generated")

    slug = _slugify(p.name).replace("-", "_") or "persona"
    trigger_word = f"{slug}_{uuid.uuid4().hex[:4]}"
    # Same words the video pipeline sends as the character description, so training and generation match
    subject = (getattr(p, "character_description", "") or "").split(",")[0].strip()[:80] or "a person"

    p.lora_training_status = "training"
    p.lora_weights_url     = ""
    p.lora_trigger_word    = trigger_word
    session.add(p); session.commit()

    threading.Thread(
        target=_run_lora_training,
        args=(pid, ref_urls, trigger_word, subject),
        daemon=True,
    ).start()

    return {
        "status":       "training",
        "trigger_word": trigger_word,
        "message":      "Training started - takes ~10-20 min. Poll /train-lora/status every 60s.",
    }


# ── AI-generated persona: faces + training images ─────────────────────────────
# Flow: /ai/faces (4 candidate faces) -> user picks one -> /{pid}/ai/training-set
# (about 20 varied images of that same person via Flux Kontext) -> Train LoRA.

AI_GENDERS = {"man": "his", "woman": "her"}
AI_AGES    = ("20s", "30s", "40s", "50s", "60s")

# (prompt, aspect ratio) - varied outfit, place, angle and expression; face/hair/skin kept by Kontext
AI_VARIATIONS = [
    ("close-up portrait, smiling warmly, outdoors in a green park, wearing a red t-shirt, daylight", "3:4"),
    ("waist-up shot, standing in a bright modern office, wearing a navy suit with a white shirt and tie", "3:4"),
    ("close-up portrait, neutral calm expression, plain light grey studio background, wearing a plain white t-shirt", "3:4"),
    ("full body shot, walking down a sunny city street, wearing a casual grey hoodie and jeans", "2:3"),
    ("medium shot, sitting at a cafe table holding a coffee cup, laughing, wearing a beige knit jumper", "3:4"),
    ("close-up portrait, three-quarter view looking slightly left, soft evening light, wearing a dark green shirt", "3:4"),
    ("waist-up shot, standing in a modern kitchen at home, wearing a blue denim shirt, relaxed smile", "3:4"),
    ("close-up selfie style photo, slight smile, in a parked car, wearing a black jacket", "3:4"),
    ("waist-up shot, outdoors on a beach at golden hour, wearing a white linen shirt", "3:4"),
    ("full body shot, standing in a living room, wearing a smart casual blazer and trousers", "2:3"),
    ("close-up portrait, serious confident expression, dark moody background, wearing a black turtleneck", "3:4"),
    ("medium shot, at a gym, wearing a sports t-shirt, slightly sweaty, natural light", "3:4"),
    ("waist-up shot, in a busy street market, wearing a yellow jacket, candid smile", "3:4"),
    ("close-up portrait, three-quarter view looking slightly right, overcast daylight, wearing a burgundy sweater", "3:4"),
    ("medium shot, at a desk with a laptop, wearing a light blue shirt, looking at the camera", "3:4"),
    ("full body shot, hiking on a countryside path, wearing outdoor clothes and a backpack", "2:3"),
    ("waist-up shot, in a restaurant, warm lighting, wearing a dark shirt, relaxed expression", "3:4"),
    ("close-up portrait, laughing naturally, bright window light indoors, wearing a striped top", "3:4"),
    ("waist-up shot, standing in front of a brick wall, wearing a leather jacket", "3:4"),
    ("medium shot, in a supermarket aisle, wearing a casual polo shirt, candid", "3:4"),
    ("close-up portrait, looking down slightly then up at the camera, soft light, wearing an olive green jacket", "3:4"),
    ("waist-up shot, in a train station, wearing a long grey coat and scarf", "3:4"),
    ("medium shot, at a garden barbecue, wearing a short-sleeve shirt, smiling", "3:4"),
    ("close-up portrait, relaxed smile, sunset light on the face, wearing a plain navy t-shirt", "3:4"),
]


class AiFaceRequest(BaseModel):
    gender:    str = "man"        # man | woman
    age:       str = "30s"
    ethnicity: str = ""           # free text, e.g. "Black", "South Asian"
    extra:     str = ""           # free text, e.g. "short beard, shaved head"


class AiTrainingSetRequest(BaseModel):
    face_url:    str
    description: str = ""
    count:       int = 20


def _ai_description(b: AiFaceRequest) -> str:
    gender = b.gender.strip().lower()
    if gender not in AI_GENDERS:
        raise HTTPException(400, "gender must be man or woman")
    age = b.age.strip().lower()
    if age not in AI_AGES:
        raise HTTPException(400, "age must be one of " + ", ".join(AI_AGES))
    eth   = re.sub(r"[,\n]", " ", b.ethnicity).strip()[:40]
    extra = re.sub(r"\s+", " ", b.extra).strip()[:100]
    base  = f"a {eth + ' ' if eth else ''}{gender} in {AI_GENDERS[gender]} {age}"
    return f"{base}, {extra}" if extra else base


def _fal_host_ok(url: str) -> bool:
    from urllib.parse import urlparse
    u = urlparse(url)
    h = (u.hostname or "").lower()
    return u.scheme == "https" and (h.endswith("fal.media") or h.endswith(".fal.ai") or h == "fal.ai")


@router.post("/ai/faces")
def ai_faces(body: AiFaceRequest, user: User = Depends(get_current_user)):
    """Generate 4 candidate faces from a short description (plain Flux, no LoRA). About $0.10."""
    if not os.getenv("FAL_KEY"):
        raise HTTPException(503, "FAL_KEY not configured")
    import fal_client as _fal
    desc = _ai_description(body)
    prompt = (f"close-up portrait photo of {desc}, looking straight at the camera, natural soft window light, "
              "plain neutral background, sharp focus, realistic skin texture, shot on a 50mm lens, photorealistic")
    try:
        res = _fal.subscribe("fal-ai/flux/dev", arguments={
            "prompt": prompt, "image_size": "portrait_4_3", "num_images": 4,
            "num_inference_steps": 28, "guidance_scale": 3.5, "enable_safety_checker": True,
        })
    except Exception as e:
        raise HTTPException(502, f"Face generation failed: {str(e)[:200]}")
    urls = [i.get("url") for i in (res.get("images") or []) if i.get("url")]
    if not urls:
        raise HTTPException(502, "No faces came back, try again")
    return {"description": desc, "urls": urls}


def _run_ai_training_set(persona_id: int, face_url: str, count: int):
    """Background: make `count` varied images of the chosen face and store them as the persona's photos."""
    import fal_client as _fal
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from sqlmodel import Session as _Sess
    from ..db import engine

    lock = threading.Lock()
    urls: list = []

    def _update(**kwargs):
        with lock, _Sess(engine) as s:
            p = s.get(Persona, persona_id)
            if p:
                for k, v in kwargs.items():
                    setattr(p, k, v)
                s.add(p); s.commit()

    def _store(img_url: str, name: str) -> str:
        data = httpx.get(img_url, timeout=60, follow_redirects=True).content
        return _upload_image_to_r2(data, name, persona_id) or img_url

    def _one(idx: int, prompt: str, ratio: str) -> str:
        full = ("Keep the exact same person: same face, skin tone, hair and facial hair. "
                f"{prompt}. Photorealistic photo, natural lighting, sharp focus.")
        last = None
        for _ in range(2):
            try:
                res = _fal.subscribe("fal-ai/flux-pro/kontext", arguments={
                    "prompt": full, "image_url": face_url, "aspect_ratio": ratio,
                    "guidance_scale": 3.5, "num_images": 1, "output_format": "jpeg", "safety_tolerance": "2",
                })
                out = (res.get("images") or [{}])[0].get("url")
                if out:
                    return _store(out, f"ai_{idx:02d}.jpg")
            except Exception as e:
                last = e
        raise RuntimeError(f"image {idx} failed: {last}")

    try:
        urls.append(_store(face_url, "ai_face.jpg"))
        _update(ref_image_urls=_list_value("ref_image_urls", urls))
        jobs = AI_VARIATIONS[:count]
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_one, i, pr, ar) for i, (pr, ar) in enumerate(jobs)]
            for f in as_completed(futs):
                try:
                    urls.append(f.result())
                    _update(ref_image_urls=_list_value("ref_image_urls", urls))
                except Exception as e:
                    print(f"[ai-set] persona {persona_id}: {e}")
        ok = len(urls) >= MIN_TRAIN_IMAGES
        _update(ref_image_urls=_list_value("ref_image_urls", urls), character_sheet_status="ready" if ok else "failed")
    except Exception as e:
        print(f"[ai-set] persona {persona_id} failed: {e}")
        _update(character_sheet_status="failed")


@router.post("/{pid}/ai/training-set")
def ai_training_set(
    pid: int, body: AiTrainingSetRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Make ~20 varied images of the chosen face (Flux Kontext, about $0.04 each) to train the LoRA on."""
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    if not os.getenv("FAL_KEY"):
        raise HTTPException(503, "FAL_KEY not configured")
    if not _fal_host_ok(body.face_url):
        raise HTTPException(400, "face_url must be an image from /ai/faces")
    if p.character_sheet_status == "generating":
        raise HTTPException(409, "Images are already being generated")
    count = max(MIN_TRAIN_IMAGES + 2, min(body.count, len(AI_VARIATIONS)))
    if body.description.strip():
        p.character_description = body.description.strip()[:300]
    p.character_sheet_status = "generating"
    p.ref_image_urls = _list_value("ref_image_urls", [])
    session.add(p); session.commit()
    threading.Thread(target=_run_ai_training_set, args=(pid, body.face_url, count), daemon=True).start()
    return {"status": "generating", "count": count + 1,
            "message": "Generating training images, about 5 minutes. Poll /character-sheet-status."}


@router.get("/{pid}/train-lora/status")
def lora_training_status(
    pid: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    return {
        "lora_training_status": getattr(p, "lora_training_status", "none"),
        "lora_training_id":     getattr(p, "lora_training_id", ""),
        "lora_weights_url":     getattr(p, "lora_weights_url", ""),
        "lora_trigger_word":    getattr(p, "lora_trigger_word", "") or "",
    }


# ── Ref-image proxy ───────────────────────────────────────────────────────────
# R2 objects are private — the browser cannot load them directly.
# This endpoint fetches one image from R2 using server-side credentials
# and streams it back to the authenticated caller.

@router.get("/{pid}/ref-image")
def proxy_ref_image(
    pid: int,
    idx: int = 0,
    db: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    from fastapi.responses import Response as FastAPIResponse
    p = db.exec(select(Persona).where(Persona.id == pid, Persona.user_id == current_user.id)).first()
    if not p:
        raise HTTPException(status_code=404, detail="Persona not found")
    urls = p.ref_image_urls if isinstance(p.ref_image_urls, list) else json.loads(p.ref_image_urls or "[]")
    if not urls or idx >= len(urls):
        raise HTTPException(status_code=404, detail="No image at that index")
    raw = urls[idx]
    sep = f"{R2_ACCOUNT_ID}.r2.cloudflarestorage.com/{R2_BUCKET_NAME}/"
    pub = (R2_PUBLIC_URL.rstrip("/") + "/") if R2_PUBLIC_URL else ""
    if sep in raw:
        key = raw.split(sep)[-1]                      # classic R2 address
    elif pub and raw.startswith(pub):
        key = raw[len(pub):]                          # public R2 address (AI-made photos)
    elif raw.startswith("https://"):
        # any other public image (for example a fal link): fetch it and pass it on
        r = httpx.get(raw, timeout=30, follow_redirects=True)
        if r.status_code != 200:
            raise HTTPException(status_code=404, detail="Image not available")
        return FastAPIResponse(content=r.content, media_type=r.headers.get("content-type", "image/jpeg"))
    else:
        key = raw.lstrip("/")
    obj = _r2_client().get_object(Bucket=R2_BUCKET_NAME, Key=key)
    content_type = obj.get("ContentType", "image/jpeg")
    return FastAPIResponse(content=obj["Body"].read(), media_type=content_type)
