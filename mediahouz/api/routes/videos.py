"""
api/routes/videos.py

Full generation pipeline:
  1. Resolve scenes from saved script or on-the-fly skill-sheet generation
  2. Per scene:
       a. If persona has reference images → fal-ai/consistent-character → scene image
       b. Else                            → prompt-only (text-to-video)
       c. fal-ai/kling-video I2V (or T2V) → raw video clip
       d. ElevenLabs TTS on voiceover_text → audio clip
       e. FFmpeg: merge video + audio → scene.mp4
  3. FFmpeg: concatenate all scene.mp4 → final.mp4
  4. Upload final.mp4 to Cloudflare R2
"""
from __future__ import annotations
import json
import math
import os
import sys
import threading
import tempfile
import httpx
from datetime import datetime
from pathlib import Path
from typing import Optional

import boto3
from botocore.client import Config
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import Video, Script, Persona, get_session
from ..auth import User, get_current_user

router = APIRouter(prefix="/api/videos", tags=["videos"])

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "/tmp/mediahouz_outputs"))

# ── Cloudflare R2 ────────────────────────────────────────────────────────────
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


def _upload_to_r2(local_path: Path, key: str) -> str:
    if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
        return str(local_path)
    client = _r2_client()
    client.upload_file(str(local_path), R2_BUCKET_NAME, key,
                       ExtraArgs={"ContentType": "video/mp4"})
    if R2_PUBLIC_URL:
        return f"{R2_PUBLIC_URL.rstrip('/')}/{key}"
    return f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com/{R2_BUCKET_NAME}/{key}"


# ── LoRA style → prompt suffix ────────────────────────────────────────────────
LORA_PROMPTS = {
    "Cinematic Gold":    "cinematic, golden hour lighting, luxury aesthetic, 35mm film, rich warm tones",
    "Blue Hour":         "blue hour twilight, cool indigo tones, moody atmospheric, editorial",
    "Warm Terracotta":   "warm terracotta tones, sun-baked, lifestyle, golden natural light",
    "Midnight Luxury":   "midnight luxury, deep blacks, neon accents, high fashion editorial",
    "Editorial White":   "editorial white minimalist, clean high-key lighting, fashion magazine",
    "Violet Dusk":       "violet dusk, purple-pink gradient sky, dreamy soft focus, cinematic",
}

def _style_suffix(lora_style: str) -> str:
    return LORA_PROMPTS.get(lora_style, "cinematic, high quality")


# ── fal.ai helpers ────────────────────────────────────────────────────────────
FAL_KEY = os.getenv("FAL_KEY", "")

# ── Replicate helpers ─────────────────────────────────────────────────────────
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "")

# The persona is not married: never let a wedding or engagement ring appear on screen.
# Flux ignores "no X" wording, so the image prompt asks for bare fingers (a positive description),
# and Kling-style video models also get a negative prompt.
NO_RING_PROMPT = "bare hands with no rings, no jewellery on the fingers, "
NO_RING_NEGATIVE = "ring, wedding ring, wedding band, engagement ring, finger jewellery, diamond ring"


def _generate_scene_image_lora(lora_weights_url: str, prompt: str, aspect_ratio: str, lora_scale: float = 0.85) -> str:
    """
    Generate a scene image via fal.ai Flux Dev LoRA.
    The LoRA weights lock the character's face+body permanently — trained once
    at persona creation, used every scene of every video.

    Returns a URL to the generated image.
    """
    import fal_client
    _ledger_add("flux_images")

    # Map aspect ratio string to fal image_size
    size_map = {
        "9:16": "portrait_16_9",
        "16:9": "landscape_16_9",
        "1:1":  "square",
    }
    image_size = size_map.get(aspect_ratio, "portrait_16_9")

    if NO_RING_PROMPT not in prompt:
        prompt = f"{prompt.rstrip(' ,')}, {NO_RING_PROMPT.rstrip(' ,')}"
    result = fal_client.subscribe(
        "fal-ai/flux-lora",
        arguments={
            "prompt": prompt,
            "loras": [{"path": lora_weights_url, "scale": lora_scale}],
            "image_size": image_size,
            "num_inference_steps": 28,
            "guidance_scale": 3.5,
            "num_images": 1,
            "output_format": "jpeg",
            "enable_safety_checker": False,
        },
    )

    images = result.get("images") or []
    if not images:
        raise RuntimeError(f"fal flux-lora returned no images. Result: {result}")
    return images[0]["url"] if isinstance(images[0], dict) else str(images[0])


def _fal_post(endpoint: str, payload: dict, timeout: int = 300) -> dict:
    """Call a fal.ai endpoint synchronously (queue → poll → result)."""
    import fal_client
    result = fal_client.subscribe(endpoint, arguments=payload)
    return result


def _generate_clip_i2v(image_url: str, prompt: str, duration: int, aspect_ratio: str, model: str,
                       negative_prompt: str = "") -> str:
    """Image-to-video: animate a scene image into a clip. Returns video URL."""
    # Verified fal endpoint IDs (confirmed from fal.ai docs Dec 2026)
    model_map = {
        "kling-v4":          "kling/v4/image-to-video",
        "kling-v3":          "fal-ai/kling-video/v3/pro/image-to-video",
        "kling-v2":          "fal-ai/kling-video/v3/pro/image-to-video",
        "minimax-h3":        "minimax/h3-max/image-to-video",
        "minimax-turbo":     "minimax/h3-max-turbo/image-to-video",
        "minimax-h3-lite":   "minimax/h3-max/image-to-video",
        "luma-ray3":         "luma/agent/ray/v3.2/image-to-video",
        "seedance":          "bytedance/seedance-2.5/image-to-video",
        "wan-3.0":           "alibaba/wan-3.0-prime/image-to-video",   # fixed: was /reference-to-video
    }
    endpoint = model_map.get(model, "fal-ai/kling-video/v3/pro/image-to-video")

    # Duration format: Luma uses "5s"/"10s"; Kling I2V only supports 5s max
    dur_val = max(int(duration), 3)
    if model == "luma-ray3":
        duration_str = "10s" if dur_val >= 8 else "5s"
    elif model in ("kling-v3", "kling-v2", "kling-v4"):
        duration_str = "5"   # Kling I2V: 10s not supported with start image
    else:
        duration_str = str(min(dur_val, 15))
    payload = {
        "image_url": image_url,
        "prompt": prompt,
        "duration": duration_str,
        "aspect_ratio": aspect_ratio,
    }
    _ledger_add("i2v_clips")
    negative_prompt = f"{negative_prompt}, {NO_RING_NEGATIVE}" if negative_prompt else NO_RING_NEGATIVE
    if model in ("kling-v3", "kling-v2", "kling-v4"):
        payload["negative_prompt"] = negative_prompt
    try:
        result = _fal_post(endpoint, payload, timeout=360)
    except Exception:
        if "negative_prompt" not in payload:
            raise
        payload.pop("negative_prompt")   # endpoint rejected the field - retry without it
        result = _fal_post(endpoint, payload, timeout=360)

    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else video
    if url:
        return url
    raise RuntimeError(f"I2V returned no video URL. Result: {result}")


def _generate_clip_multiref(image_urls: list, prompt: str, duration: int, aspect_ratio: str) -> str:
    """Several reference pictures (e.g. a cat AND a dog) -> one clip, via Kling Omni Pro reference-to-video.
    Pictures are referred to in the prompt as @Image1, @Image2, ... in the order given."""
    urls = [u for u in image_urls if u][:7]
    tags = ", ".join(f"@Image{n + 1}" for n in range(len(urls)))
    full = f"The characters and setting shown in {tags} must look exactly like the reference pictures. {prompt}"
    ar = aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1") else "9:16"
    dur = str(min(max(int(duration), 3), 10))
    payload = {"prompt": full[:2500], "image_urls": urls, "duration": dur, "aspect_ratio": ar}
    _ledger_add("i2v_clips")
    result = _fal_post("fal-ai/kling-video/omni/pro/reference-to-video", payload, timeout=420)
    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else video
    if url:
        return url
    raise RuntimeError(f"multi-reference clip returned no video: {str(result)[:300]}")


# Text-to-video models ignore "no people" wording (the word itself pulls people in), so empty-room scenes
# are described positively and also send a negative prompt.
EMPTY_SCENE_NEGATIVE = ("people, person, man, woman, child, crowd, human, face, hands, silhouette, "
                        "figure in the background, reflection of a person, blur, distort, low quality")
SOLO_SCENE_NEGATIVE = "crowd, extra people, group of people, people in the background, blur, distort, low quality"
EMPTY_SCENE_STYLE = "natural daylight, realistic documentary look, true-to-life colours"


def _is_empty_scene(text: str) -> bool:
    return "no people" in (text or "").lower()


def _empty_scene_prompt(text: str) -> str:
    import re as _re
    t = _re.sub(r",?\s*no people\b\.?", "", text, flags=_re.I).strip().rstrip(",")
    return f"{t}, an unoccupied space, nobody present, completely still apart from the camera move"


def _generate_clip_t2v(prompt: str, duration: int, aspect_ratio: str, model: str,
                       negative_prompt: str = "") -> str:
    """Text-to-video fallback when no reference image is available."""
    # Verified fal T2V endpoint IDs (confirmed from fal.ai docs Dec 2026)
    model_map = {
        "kling-v4":          "kling/v4/text-to-video",
        "kling-v3":          "fal-ai/kling-video/v3/pro/text-to-video",
        "kling-v2":          "fal-ai/kling-video/v3/pro/text-to-video",
        "minimax-h3":        "minimax/h3-max/text-to-video",
        "minimax-turbo":     "minimax/h3-max-turbo/text-to-video",
        "minimax-h3-lite":   "minimax/h3-max/text-to-video",
        "luma-ray3":         "luma/agent/ray/v3.2/text-to-video",
        "seedance":          "bytedance/seedance-2.5/text-to-video",
        "veo-3.1-lite":      "fal-ai/veo3.1/fast/text-to-video",       # fixed: was fal-ai/veo2 (dead)
    }
    endpoint = model_map.get(model, "fal-ai/kling-video/v3/pro/text-to-video")
    _ledger_add("t2v_clips")

    # Duration format: Luma uses "5s"/"10s"; all other models use plain integer string "5"/"10"
    dur_val = max(int(duration), 3)
    if model == "luma-ray3":
        duration_str = "10s" if dur_val >= 8 else "5s"
    else:
        duration_str = str(min(dur_val, 15))
    payload = {
        "prompt": prompt,
        "duration": duration_str,
        "aspect_ratio": aspect_ratio,
    }
    if negative_prompt and model in ("kling-v3", "kling-v2", "kling-v4"):
        payload["negative_prompt"] = negative_prompt
    try:
        result = _fal_post(endpoint, payload, timeout=360)
    except Exception:
        if "negative_prompt" not in payload:
            raise
        payload.pop("negative_prompt")   # endpoint rejected the field - retry without it
        result = _fal_post(endpoint, payload, timeout=360)

    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else video
    if url:
        return url
    raise RuntimeError(f"T2V returned no video URL. Result: {result}")


def _download_url(url: str, dest: Path):
    """Download a remote URL to a local file."""
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_bytes(65536):
                f.write(chunk)


# ── ElevenLabs voiceover ──────────────────────────────────────────────────────
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_KEY", os.getenv("ELEVENLABS_API_KEY", ""))
DEFAULT_VOICE_ID   = os.getenv("ELEVENLABS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL")  # Rachel

# Groq models tried in order for auto-narration
_GROQ_NARRATION_MODELS = [
    "openai/gpt-oss-120b",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "llama-3.1-70b-versatile",
    "gemma2-9b-it",
]


def _auto_narrate(visual_description: str, scene_index: int, total_scenes: int) -> str:
    """Generate a 20-30 word calm first-person narration from a visual description."""
    groq_key = os.getenv("GROQ_API_KEY", os.getenv("GROQ_KEY", ""))
    if not groq_key or not visual_description:
        return ""
    try:
        from groq import Groq
        client = Groq(api_key=groq_key)
        prompt = (
            f"Write a 20-30 word line spoken by the PERSON in the scene — as if they are talking "
            f"directly to the camera/audience about their life, in their own voice. "
            f"Scene {scene_index + 1} of {total_scenes}. "
            f"The scene shows: {visual_description[:300]}\n\n"
            "Rules: first-person, direct address ('I', 'you', 'we'), conversational, never boastful, "
            "no prices, no 'luxury'/'amazing'/'incredible'. Confident but understated. "
            "British cadence. The person is speaking, not a narrator. "
            "Return ONLY the spoken line, nothing else."
        )
        for model in _GROQ_NARRATION_MODELS:
            try:
                resp = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.8,
                    max_tokens=100,
                )
                return resp.choices[0].message.content.strip()
            except Exception:
                continue
    except Exception as e:
        print(f"[auto_narrate] failed: {e}", flush=True)
    return ""


def _generate_voiceover(text: str, voice_id: str, dest: Path, voice_settings: dict | None = None) -> bool:
    _ledger_add("tts_calls")
    """Generate TTS audio for a scene. Returns True if successful."""
    if not text or not ELEVENLABS_API_KEY:
        return False
    vs = voice_settings if isinstance(voice_settings, dict) else {}
    def _num(v, lo, hi, default):
        try:
            return max(lo, min(hi, float(v)))
        except (TypeError, ValueError):
            return default
    _vo_model = vs.get("model_id") if vs.get("model_id") in ("eleven_turbo_v2", "eleven_multilingual_v2") else "eleven_multilingual_v2"
    _vo_settings = {"stability": _num(vs.get("stability"), 0.0, 1.0, 0.5),
                    "similarity_boost": _num(vs.get("similarity_boost"), 0.0, 1.0, 0.75)}
    _speed = _num(vs.get("speed"), 0.7, 1.2, 1.0)
    if abs(_speed - 1.0) > 0.001:
        _vo_settings["speed"] = _speed
    try:
        resp = httpx.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            headers={
                "xi-api-key": ELEVENLABS_API_KEY,
                "Content-Type": "application/json",
            },
            json={
                "text": text,
                "model_id": _vo_model,
                "voice_settings": _vo_settings,
            },
            timeout=60,
        )
        if resp.status_code == 200:
            dest.write_bytes(resp.content)
            return True
    except Exception:
        pass
    return False


def _upload_audio_to_r2(audio_path: Path, video_id: int) -> str | None:
    """Upload audio file to R2 and return public URL, or None if R2 not configured."""
    if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
        return None
    try:
        key = f"audio/video_{video_id}/{audio_path.name}"
        client = _r2_client()
        client.upload_file(str(audio_path), R2_BUCKET_NAME, key,
                           ExtraArgs={"ContentType": "audio/mpeg"})
        if R2_PUBLIC_URL:
            return f"{R2_PUBLIC_URL.rstrip('/')}/{key}"
        return None
    except Exception as exc:
        print(f"[video {video_id}] audio upload to R2 failed: {exc!r}", flush=True)
        return None


def _upload_image_to_r2(image_path: Path, key: str) -> str | None:
    """Upload image file to R2 and return public URL, or None if R2 not configured."""
    if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
        return None
    try:
        client = _r2_client()
        client.upload_file(str(image_path), R2_BUCKET_NAME, key,
                           ExtraArgs={"ContentType": "image/jpeg"})
        if R2_PUBLIC_URL:
            return f"{R2_PUBLIC_URL.rstrip('/')}/{key}"
        return None
    except Exception:
        return None


# ── Paid-call ledger: counts every billable API call made while generating ONE video ──
# Read the "PAID CALL SUMMARY" line at the end of the video's log, then compare it with the
# fal.ai usage dashboard. If the dashboard shows more calls than the summary, the extra
# calls did not come from this pipeline run (e.g. a duplicate request or a restarted worker).
_ledger = threading.local()


def _ledger_add(kind: str, units: float = 1.0):
    d = getattr(_ledger, "d", None)
    if d is not None:
        d[kind] = d.get(kind, 0) + units


def _ledger_summary(video_id: int, note: str = ""):
    d = getattr(_ledger, "d", None) or {}
    fabric_rate = 0.08 if FABRIC_RESOLUTION == "480p" else 0.15
    parts = [f"{k}={round(v, 1) if isinstance(v, float) else v}" for k, v in sorted(d.items())]
    fab_cost = d.get("fabric_seconds", 0) * fabric_rate
    kling_cost = d.get("kling_avatar_seconds", 0) * KLING_AVATAR_RATE
    extra = f" | Kling Avatar est. ${kling_cost:.2f}" if d.get("kling_avatar_seconds") else ""
    _log(video_id, f"PAID CALL SUMMARY{(' (' + note + ')') if note else ''}: "
                   f"{', '.join(parts) or 'none'} | Fabric est. ${fab_cost:.2f} at {FABRIC_RESOLUTION}{extra}")


def _log(video_id: int, msg: str):
    """Append a log line to the video's log file, and echo it to the Railway logs."""
    try:
        print(f"[video {video_id}] {msg}", flush=True)
    except Exception:
        pass
    try:
        log_path = OUTPUT_DIR / f"video_{video_id}" / "generation.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a") as f:
            f.write(f"[{datetime.utcnow().isoformat()}] {msg}\n")
    except Exception:
        pass


def _generate_talking_head(image_url: str, audio_url: str) -> str:
    """Use fal Hedra to generate a talking head video from portrait + audio."""
    import fal_client
    # Try known endpoint variants — fal app IDs can vary
    for endpoint in ["fal-ai/hedra/character-3", "hedra/character-3", "fal-ai/hedra-character-3"]:
        try:
            result = fal_client.subscribe(
                endpoint,
                arguments={
                    "portrait_image_url": image_url,
                    "audio_url": audio_url,
                },
            )
            video = result.get("video") or {}
            url = video.get("url") if isinstance(video, dict) else str(video)
            if url:
                return url
        except Exception as e:
            if "not found" in str(e).lower() or "not exist" in str(e).lower():
                continue
            raise
    raise RuntimeError("Hedra: no working endpoint found")


def _generate_sadtalker(image_url: str, audio_url: str) -> str:
    """Use fal SadTalker as fallback — takes portrait image + audio → talking head video."""
    import fal_client
    result = fal_client.subscribe(
        "fal-ai/sadtalker",
        arguments={
            "source_image_url": image_url,
            "driven_audio_url": audio_url,
            "face_model_resolution": "256",
            "expression_scale": 1.0,
            "still_mode": False,
            "preprocess": "crop",
        },
    )
    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else str(video)
    if not url:
        raise RuntimeError(f"SadTalker returned no video. Result: {result}")
    return url


def _upload_video_to_r2(video_path: Path, key: str) -> str | None:
    """Upload a video to R2 and return its public URL."""
    if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
        return None
    try:
        client = _r2_client()
        client.upload_file(str(video_path), R2_BUCKET_NAME, key,
                           ExtraArgs={"ContentType": "video/mp4"})
        if R2_PUBLIC_URL:
            return f"{R2_PUBLIC_URL.rstrip('/')}/{key}"
        return None
    except Exception:
        return None


def _generate_clip_wan_lora(image_url: str, prompt: str, lora_url: str, aspect_ratio: str) -> str:
    """Wan 2.2 I2V with native LoRA — face locked from frame 1, no swap needed."""
    import fal_client
    result = fal_client.subscribe(
        "fal-ai/wan/v2.2-a14b/image-to-video/lora",
        arguments={
            "image_url":    image_url,
            "prompt":       prompt,
            "loras":        [{"path": lora_url, "scale": 1.0}],
            "num_frames":   81,   # ~5s at 16fps
            "resolution":   "720p",
            "aspect_ratio": aspect_ratio,
        },
    )
    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else str(video)
    if not url:
        raise RuntimeError(f"Wan LoRA I2V returned no video. Result: {result}")
    return url


def _faceswap_video(motion_video_url: str, face_image_url: str) -> str:
    """
    PixVerse Swap: replace the drifted face in a Kling motion clip with the
    persona's actual face from the LoRA reference image.
    motion_video_url : public URL of the Kling I2V clip
    face_image_url   : public URL of the Flux LoRA persona keyframe
    Returns URL of the face-consistent motion video.
    """
    import fal_client
    result = fal_client.subscribe(
        "fal-ai/pixverse/swap",
        arguments={
            "video_url":              motion_video_url,
            "image_url":              face_image_url,
            "mode":                   "person",
            "resolution":             "720p",
            "enable_safety_checker":  False,
        },
    )
    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else None
    if not url:
        raise RuntimeError(f"PixVerse swap returned no video. Result: {result}")
    return url


FABRIC_RESOLUTION = os.getenv("FABRIC_RESOLUTION", "480p")

# Kling negative prompt for vlog clips (keeps motion at normal speed and the mouth closed)
VLOG_NEGATIVE = (
    "slow motion, speed ramp, face morphing, changing face, different person, distorted hands, "
    "extra fingers, extra arms, warped utensils, floating objects, plastic skin, talking, lip movement, "
    "text, subtitles, watermark, logo, readable brand names, flicker, jitter, sudden camera cut, "
    "cartoon, CGI look, blurry face"
)   # "480p" ($0.08/s, default) or "720p" ($0.15/s)


# fal_client.subscribe() waits with no deadline, so a missed "finished" signal can hang a video for hours.
# This submits the job, polls its status every few seconds and gives up after FAL_PIECE_TIMEOUT seconds.
FAL_PIECE_TIMEOUT = int(os.getenv("FAL_PIECE_TIMEOUT", "1200"))
FAL_POLL_SECONDS = 5
# A talking-head piece is about 12 seconds of video and normally finishes in a few minutes. Waiting 20 minutes
# made a stuck job look frozen for an hour, so each piece gets a shorter deadline, then one retry.
TALKING_HEAD_PIECE_TIMEOUT = int(os.getenv("TALKING_HEAD_PIECE_TIMEOUT", "600"))


def _fal_run(endpoint: str, arguments: dict, max_wait: int = 0, video_id: int = 0, on_submit=None):
    import time
    import fal_client
    max_wait = max_wait or FAL_PIECE_TIMEOUT
    handle = fal_client.submit(endpoint, arguments=arguments)
    rid = getattr(handle, "request_id", "?")
    if video_id:
        _log(video_id, f"fal request {rid} submitted to {endpoint}")
    if on_submit:
        try:
            on_submit(rid)
        except Exception:
            pass
    start = time.time()
    last_beat = start
    while True:
        status = handle.status()
        if isinstance(status, fal_client.Completed):
            break
        waited = time.time() - start
        if video_id and time.time() - last_beat >= 45:   # heartbeat: shows queued vs running in the log
            last_beat = time.time()
            pos = getattr(status, "position", None)
            state = type(status).__name__ + (f" (queue position {pos})" if pos is not None else "")
            _log(video_id, f"fal request {rid}: {state}, waited {int(waited)}s of {max_wait}s")
        if waited > max_wait:
            try:   # stop the abandoned job so it is not left running on fal
                handle.cancel()
                if video_id:
                    _log(video_id, f"fal request {rid} cancelled after {max_wait}s")
            except Exception:
                pass
            raise TimeoutError(f"fal request {rid} on {endpoint} not finished after {max_wait}s")
        time.sleep(FAL_POLL_SECONDS)
    return handle.get()


def _generate_fabric_talking(image_url: str, audio_url: str, resolution: str = "", on_submit=None, video_id: int = 0) -> str:
    """
    VEED Fabric 1.0: still image + speech audio -> talking video, mouth synced to the audio.
    The output video is exactly as long as the audio. Returns the video URL.
    """
    import fal_client
    _ledger_add("fabric_calls")
    result = _fal_run(
        "veed/fabric-1.0",
        {
            "image_url":  image_url,
            "audio_url":  audio_url,
            "resolution": resolution or FABRIC_RESOLUTION,
        },
        max_wait=TALKING_HEAD_PIECE_TIMEOUT, video_id=video_id, on_submit=on_submit,
    )
    url = _extract_video_url(result)
    if not url:
        raise RuntimeError(f"Fabric returned no video. Result: {result}")
    return url


# Talking-head engines. "premium" = VEED Fabric, "standard" = Kling AI Avatar (about 30% cheaper at 480p Fabric).
# TALKING_HEAD_QUALITY sets the default when a request does not choose; KLING_AVATAR_ENDPOINT can point at the
# Pro tier ("fal-ai/kling-video/ai-avatar/v2/pro") if you want the higher-detail Kling model.
TALKING_HEAD_QUALITY = os.getenv("TALKING_HEAD_QUALITY", "premium").strip().lower()
KLING_AVATAR_ENDPOINT = os.getenv("KLING_AVATAR_ENDPOINT", "fal-ai/kling-video/ai-avatar/v2/standard")
KLING_AVATAR_RATE = 0.115 if "/pro" in KLING_AVATAR_ENDPOINT else 0.0562   # $ per second on fal


def _talking_engine(quality: str = "") -> str:
    """'fabric' or 'kling' from the per-video choice, falling back to the TALKING_HEAD_QUALITY default."""
    q = (quality or TALKING_HEAD_QUALITY or "premium").strip().lower()
    return "kling" if q in ("standard", "kling", "cheap", "economy") else "fabric"


def _generate_kling_avatar(image_url: str, audio_url: str, on_submit=None, video_id: int = 0) -> str:
    """Kling AI Avatar: still image + speech audio -> talking video as long as the audio. Returns the video URL."""
    import fal_client
    _ledger_add("kling_avatar_calls")
    result = _fal_run(KLING_AVATAR_ENDPOINT, {"image_url": image_url, "audio_url": audio_url},
                      max_wait=TALKING_HEAD_PIECE_TIMEOUT, video_id=video_id, on_submit=on_submit)
    url = _extract_video_url(result)
    if not url:
        raise RuntimeError(f"Kling Avatar returned no video. Result: {result}")
    return url


def _extract_video_url(result) -> str:
    """Pull a video URL out of the different result shapes fal lipsync models return."""
    if not isinstance(result, dict):
        return ""
    video = result.get("video")
    if isinstance(video, dict) and video.get("url"):
        return video["url"]
    if isinstance(video, str) and video:
        return video
    return result.get("video_url") or result.get("url") or ""


def _generate_lipsync_on_video(video_url: str, audio_url: str) -> str:
    """
    Lip sync a video clip to new audio. Tries, in order:
      1. VEED Lipsync 2.0  (veed/lipsync/v2, ~$0.07/s) — primary
      2. SyncLabs          (fal-ai/sync-lipsync, bounce mode) — fallback
      3. LatentSync        (fal-ai/latentsync, front-facing only, cheapest) — last resort
    Each attempt is logged so Railway logs show which model produced the result.
    """
    import fal_client

    # 1. VEED Lipsync 2.0 — only takes video_url + audio_url
    try:
        result = fal_client.subscribe(
            "veed/lipsync/v2",
            arguments={"video_url": video_url, "audio_url": audio_url},
        )
        url = _extract_video_url(result)
        if url:
            print("[lipsync] VEED Lipsync 2.0 OK", flush=True)
            return url
        print(f"[lipsync] VEED Lipsync 2.0 returned no video: {result}", flush=True)
    except Exception as veed_exc:
        print(f"[lipsync] VEED Lipsync 2.0 failed: {veed_exc}", flush=True)

    # 2. SyncLabs
    try:
        result = fal_client.subscribe(
            "fal-ai/sync-lipsync",
            arguments={
                "video_url": video_url,
                "audio_url": audio_url,
                "model":     "sync-1.9.0-beta",
                "sync_mode": "bounce",
            },
        )
        url = _extract_video_url(result)
        if url:
            print("[lipsync] SyncLabs OK", flush=True)
            return url
        print(f"[lipsync] SyncLabs returned no video: {result}", flush=True)
    except Exception as sync_exc:
        print(f"[lipsync] SyncLabs failed: {sync_exc}", flush=True)

    # 3. LatentSync
    result = fal_client.subscribe(
        "fal-ai/latentsync",
        arguments={"video_url": video_url, "audio_url": audio_url},
    )
    url = _extract_video_url(result)
    if not url:
        raise RuntimeError(f"VEED, SyncLabs and LatentSync all failed. Last result: {result}")
    print("[lipsync] LatentSync OK (fallback)", flush=True)
    return url


def _lipsync_chunked_image(
    portrait_url: str,
    portrait_r2_url: str,
    full_audio_path: Path,
    out_dir: Path,
    video_id: int,
) -> Path:
    """
    Proper long-form lip sync via chunking — consistent face throughout:
      1. Split full audio into ~10s chunks
      2. For each chunk: call VEED Fabric (or Wav2Lip) with the SAME portrait
         IMAGE + chunk audio → perfectly synced segment, consistent appearance
      3. Concatenate all segments → full lip-synced video for the whole duration

    Key: we pass the portrait IMAGE directly to each chunk (not I2V), so the
    face, outfit and background are identical in every segment.
    """
    import fal_client as _fal

    audio_dur = _audio_duration(full_audio_path)
    chunk_dur = 10.0  # 10s chunks — VEED Fabric handles this comfortably
    num_chunks = math.ceil(audio_dur / chunk_dur)
    chunk_videos: list[str] = []

    for i in range(num_chunks):
        start = i * chunk_dur
        actual_dur = min(chunk_dur, audio_dur - start)

        # Extract this chunk's audio
        chunk_audio = out_dir / f"chunk_{i}_audio.mp3"
        os.system(
            f'ffmpeg -y -i "{full_audio_path}" -ss {start:.3f} -t {actual_dur:.3f} '
            f'-c:a libmp3lame "{chunk_audio}" -loglevel error'
        )
        if not chunk_audio.exists() or chunk_audio.stat().st_size < 100:
            break

        # Upload chunk audio to R2
        chunk_audio_key = f"audio/video_{video_id}/chunk_{i}.mp3"
        chunk_audio_r2 = None
        try:
            _r2_client().upload_file(
                str(chunk_audio), R2_BUCKET_NAME, chunk_audio_key,
                ExtraArgs={"ContentType": "audio/mpeg"}
            )
            chunk_audio_r2 = f"{R2_PUBLIC_URL.rstrip('/')}/{chunk_audio_key}"
        except Exception:
            pass

        if not chunk_audio_r2:
            break

        chunk_path = out_dir / f"chunk_{i}.mp4"
        synced_url = None

        # LatentSync on chunk (cheap: $0.005/sec)
        try:
            synced_url = _generate_lipsync_on_video(portrait_r2_url, chunk_audio_r2)
        except Exception:
            pass

        # Fallback: Wav2Lip (also takes image + audio directly)
        if not synced_url:
            try:
                result = _fal.subscribe(
                    "fal-ai/wav2lip",
                    arguments={"face_url": portrait_r2_url, "audio_url": chunk_audio_r2},
                )
                synced_url = (result.get("video") or {}).get("url") or result.get("url")
            except Exception:
                pass

        if synced_url:
            _download_url(synced_url, chunk_path)
        else:
            # Both failed — use silent freeze-frame for this chunk as placeholder
            break

        chunk_videos.append(str(chunk_path))

    if not chunk_videos:
        raise RuntimeError("Chunked lip sync: no chunks produced")

    # Concatenate all synced chunks into final video
    out_path = out_dir / "lipsync_full.mp4"
    concat_file = out_dir / "ls_concat.txt"
    concat_file.write_text("\n".join(f"file '{p}'" for p in chunk_videos))
    os.system(
        f'ffmpeg -y -f concat -safe 0 -i "{concat_file}" -c copy "{out_path}" -loglevel error'
    )
    return out_path


def _audio_duration(audio_path: Path) -> float:
    """Return duration of audio file in seconds using ffprobe."""
    import subprocess
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True, timeout=10,
        )
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def _merge_av(video_path: Path, audio_path: Path, out_path: Path):
    """Talking head merge: audio drives duration — video freezes on last frame if shorter."""
    audio_dur = _audio_duration(audio_path)
    if audio_dur > 0:
        os.system(
            f'ffmpeg -y -i "{video_path}" -i "{audio_path}" '
            f'-vf "tpad=stop_mode=clone:stop_duration={audio_dur:.3f}" '
            f'-c:v libx264 -c:a aac -t {audio_dur:.3f} "{out_path}" -loglevel error'
        )
    else:
        os.system(
            f'ffmpeg -y -i "{video_path}" -i "{audio_path}" '
            f'-c:v copy -c:a aac -shortest "{out_path}" -loglevel error'
        )


def _merge_av_cinematic(video_path: Path, audio_path: Path, out_path: Path):
    """Cinematic merge: video drives duration — audio is trimmed to fit the clip exactly.
    No freeze frame. Cross-fade transition baked in."""
    vid_dur = _audio_duration(video_path)  # ffprobe works on video too
    if vid_dur <= 0:
        vid_dur = 5.0
    # Trim audio to video duration, re-encode both for smooth concat
    os.system(
        f'ffmpeg -y -i "{video_path}" -i "{audio_path}" '
        f'-t {vid_dur:.3f} -map 0:v -map 1:a '
        f'-c:v libx264 -c:a aac -ar 44100 '
        f'"{out_path}" -loglevel error'
    )


# ── Talking head: chunked Fabric (keeps the face from drifting over a long clip) ──────────────
# One long Fabric clip drifts away from the portrait over time. Instead the voiceover is cut at natural
# pauses into ~12s pieces, EACH piece is generated from the SAME original portrait, and the pieces are joined.
# Cost is per output second, so the total is the same. Set TALKING_HEAD_CHUNK_SECONDS=0 for one single call.
TALKING_HEAD_CHUNK_SECONDS = float(os.getenv("TALKING_HEAD_CHUNK_SECONDS", "12"))
# Every other piece is punched in slightly so each join reads as a deliberate jump cut (1.0 = no zoom).
TALKING_HEAD_JUMP_ZOOM = float(os.getenv("TALKING_HEAD_JUMP_ZOOM", "1.12"))


def _video_size(path: Path):
    """(width, height) of a video, rounded down to even numbers, or (0, 0) if unreadable."""
    import subprocess
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
             "-of", "csv=p=0:s=x", str(path)],
            capture_output=True, text=True, timeout=15,
        )
        w, h = r.stdout.strip().split("x")
        return int(w) // 2 * 2, int(h) // 2 * 2
    except Exception:
        return 0, 0


def _silence_midpoints(audio_path: Path) -> list:
    """Times (seconds) in the middle of pauses in the speech - safe places to cut.

    Pauses in real voiceovers are often not deep silence, so a fixed threshold finds almost nothing.
    Start strict and loosen step by step until there are enough pauses to cut on (about one per 8 seconds).
    """
    import re as _re
    import subprocess
    total = _audio_duration(audio_path)
    want = max(2, int(total / 8))
    best = []
    for noise_db in (-35, -30, -26, -23, -20):
        try:
            r = subprocess.run(
                ["ffmpeg", "-i", str(audio_path), "-af", f"silencedetect=noise={noise_db}dB:d=0.15",
                 "-f", "null", "-"],
                capture_output=True, text=True, timeout=120,
            )
        except Exception:
            return best
        starts = [float(x) for x in _re.findall(r"silence_start: (-?[0-9.]+)", r.stderr)]
        ends = [float(x) for x in _re.findall(r"silence_end: (-?[0-9.]+)", r.stderr)]
        cuts = [(a + b) / 2 for a, b in zip(starts, ends) if (a + b) / 2 > 0.5]
        if len(cuts) > len(best):
            best = cuts
        if len(cuts) >= want:
            break
    return best


def _plan_chunks(total: float, cuts: list, target: float, min_len: float = 4.0) -> list:
    """[(start, end), ...] pieces of about `target` seconds, cut at pauses where possible."""
    max_len = target * 1.6
    bounds, start = [0.0], 0.0
    while total - start > max_len:
        near = [c for c in cuts if start + min_len <= c <= start + max_len]
        cut = min(near, key=lambda c: abs(c - (start + target))) if near else start + target
        bounds.append(cut)
        start = cut
    bounds.append(total)
    pieces = list(zip(bounds[:-1], bounds[1:]))
    if len(pieces) > 1 and pieces[-1][1] - pieces[-1][0] < 2.5:   # no tiny tail piece
        pieces[-2] = (pieces[-2][0], pieces[-1][1])
        pieces.pop()
    return pieces


def _stitch_lip_pieces(done, out_dir: Path) -> Path:
    """Join talking-head pieces [(index, path), ...] into one mp4 (same size/encoding, alternate jump-cut zoom)."""
    import subprocess
    base_w, base_h = _video_size(done[0][1])
    zoom = TALKING_HEAD_JUMP_ZOOM
    norm = []
    for i, path in done:
        n = out_dir / f"lip_norm_{i}.mp4"
        w, h = (base_w, base_h) if base_w else _video_size(path)
        if base_w and zoom > 1.0 and i % 2 == 1:
            vf = (f"crop=trunc(iw/{zoom}/2)*2:trunc(ih/{zoom}/2)*2:(iw-out_w)/2:(ih-out_h)*0.35,"
                  f"scale={w}:{h}:flags=lanczos")
        elif base_w:
            vf = f"scale={w}:{h}"
        else:
            vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(path), "-c:v", "libx264", "-preset", "fast", "-crf", "20",
             "-c:a", "aac", "-ar", "44100", "-ac", "2", "-vf", vf, str(n), "-loglevel", "error"],
            check=True, timeout=300,
        )
        norm.append(n)
    list_file = out_dir / "lip_concat.txt"
    list_file.write_text("\n".join(f"file '{n.as_posix()}'" for n in norm))
    joined = out_dir / "lip_joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                    "-c", "copy", str(joined), "-loglevel", "error"], check=True, timeout=300)
    return joined


def _lip_manifest_key(video_id: int) -> str:
    return f"videos/video_{video_id}/lip_jobs.json"


def _save_lip_manifest(video_id: int, manifest: dict):
    """Keep the fal request ids in R2 so a restarted server can still finish the video. Best effort."""
    try:
        if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
            return
        _r2_client().put_object(Bucket=R2_BUCKET_NAME, Key=_lip_manifest_key(video_id),
                                Body=json.dumps(manifest).encode(), ContentType="application/json")
    except Exception as exc:
        _log(video_id, f"could not save piece manifest: {exc}")


def _load_lip_manifest(video_id: int):
    try:
        if not R2_ACCOUNT_ID or not R2_ACCESS_KEY_ID:
            return None
        obj = _r2_client().get_object(Bucket=R2_BUCKET_NAME, Key=_lip_manifest_key(video_id))
        return json.loads(obj["Body"].read())
    except Exception:
        return None


def _finish_from_manifest(video_id: int, manifest: dict):
    """Collect the finished pieces from fal by request id, join them, upload and mark the video done."""
    import time
    import fal_client
    from sqlmodel import Session as _Sess
    from ..db import engine as _db_engine
    out_dir = OUTPUT_DIR / f"video_{video_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    endpoint = manifest["endpoint"]
    pieces = manifest.get("pieces") or {}
    if not pieces:
        raise RuntimeError("no fal pieces were recorded for this video")
    _log(video_id, f"Resuming: collecting {len(pieces)} piece(s) from fal")
    done = []
    for i_str, rid in sorted(pieces.items(), key=lambda kv: int(kv[0])):
        start = time.time()
        while True:
            st = fal_client.status(endpoint, rid)
            if isinstance(st, fal_client.Completed):
                break
            if time.time() - start > FAL_PIECE_TIMEOUT:
                raise TimeoutError(f"piece {i_str} ({rid}) still not finished")
            time.sleep(FAL_POLL_SECONDS)
        url = _extract_video_url(fal_client.result(endpoint, rid))
        if not url:
            raise RuntimeError(f"piece {i_str} ({rid}) has no video")
        dest = out_dir / f"lip_chunk_{i_str}.mp4"
        _download_url(url, dest)
        done.append((int(i_str), dest))
    joined = _stitch_lip_pieces(done, out_dir)
    final = out_dir / "final.mp4"
    import shutil as _sh
    _sh.copy2(str(joined), str(final))
    try:
        public_url = _upload_to_r2(final, f"videos/video_{video_id}/final.mp4")
    except Exception:
        public_url = str(final)
    secs = int(_audio_duration(final)) or 30
    with _Sess(_db_engine) as s:
        v = s.get(Video, video_id)
        if v:
            v.status, v.progress, v.output_path = "done", 100, public_url
            v.duration_sec, v.finished_at, v.error = secs, datetime.utcnow(), None
            s.add(v); s.commit()
    _log(video_id, f"Resumed and finished: {secs}s video ready")


def resume_orphaned_jobs():
    """Run at startup. A restart (for example a deploy) kills a running generation thread. For videos left
    mid-generation, finish them from the saved fal pieces, or mark them failed so they do not hang forever."""
    try:
        from datetime import timedelta
        from sqlmodel import Session as _Sess
        from ..db import engine as _db_engine
        cutoff = datetime.utcnow() - timedelta(hours=6)
        with _Sess(_db_engine) as s:
            stuck = [v.id for v in s.exec(select(Video).where(Video.status.in_(["generating", "pending"]))).all()
                     if v.created_at and v.created_at > cutoff]
    except Exception as exc:
        print(f"[resume] could not check for orphaned videos: {exc}", flush=True)
        return
    for vid in stuck:
        manifest = _load_lip_manifest(vid)
        if not manifest:
            _mark_failed(vid, "The server restarted during generation, so this video was stopped. Please run it again.")
            continue
        print(f"[resume] video {vid}: resuming from {len(manifest.get('pieces', {}))} saved piece(s)", flush=True)
        try:
            _finish_from_manifest(vid, manifest)
        except Exception as exc:
            _log(vid, f"Resume failed: {exc!r}")
            _mark_failed(vid, f"Could not finish after a server restart: {exc}")


def _is_cancelled(video_id: int) -> bool:
    """True when the user deleted or cancelled this video while it was generating."""
    try:
        from sqlmodel import Session as _Sess
        from ..db import engine as _db_engine
        with _Sess(_db_engine) as s:
            v = s.get(Video, video_id)
            return v is None or v.status == "cancelled"
    except Exception:
        return False   # if the check itself fails, keep generating rather than killing a good job


def _mark_failed(video_id: int, message: str):
    try:
        from sqlmodel import Session as _Sess
        from ..db import engine as _db_engine
        with _Sess(_db_engine) as s:
            v = s.get(Video, video_id)
            if v:
                v.status, v.error, v.finished_at = "error", message, datetime.utcnow()   # the frontend stops polling on "error"
                s.add(v); s.commit()
    except Exception as exc:
        print(f"[resume] could not mark video {video_id} failed: {exc}", flush=True)


def _fabric_talking_chunked(portrait_url: str, full_audio_path: Path, out_dir: Path, video_id: int, engine: str = "fabric", on_progress=None):
    """Talking head (Fabric or Kling Avatar) built from several short pieces, each from the same portrait.
    Returns the joined mp4."""
    import subprocess
    from concurrent.futures import ThreadPoolExecutor

    use_kling = engine == "kling"
    gen = _generate_kling_avatar if use_kling else _generate_fabric_talking
    label = "Kling Avatar" if use_kling else "Fabric"
    total = _audio_duration(full_audio_path)
    if total <= 0:
        raise RuntimeError("could not read voiceover duration")
    if TALKING_HEAD_CHUNK_SECONDS <= 0:
        pieces = [(0.0, total)]
    else:
        pieces = _plan_chunks(total, _silence_midpoints(full_audio_path), max(6.0, TALKING_HEAD_CHUNK_SECONDS))
    _log(video_id, f"{label} chunked: voiceover {total:.1f}s -> {len(pieces)} piece(s): "
                   + ", ".join(f"{b - a:.1f}s" for a, b in pieces) + " (same portrait for every piece)")

    jobs = []
    for i, (a, b) in enumerate(pieces):
        piece_audio = out_dir / f"voice_chunk_{i}.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(full_audio_path), "-ss", f"{a:.3f}", "-to", f"{b:.3f}",
             "-c:a", "libmp3lame", "-q:a", "2", str(piece_audio), "-loglevel", "error"],
            check=True, timeout=120,
        )
        url = _upload_audio_to_r2(piece_audio, video_id)
        if not url:
            raise RuntimeError("could not upload an audio piece to a public URL")
        jobs.append((i, url))

    # worker threads cannot write to the per-thread ledger, so count here
    _ledger_add("kling_avatar_seconds" if use_kling else "fabric_seconds", total)
    _ledger_add("kling_avatar_calls" if use_kling else "fabric_calls", len(jobs))

    endpoint = KLING_AVATAR_ENDPOINT if use_kling else "veed/fabric-1.0"
    manifest = {"engine": engine, "endpoint": endpoint, "total": total, "pieces": {}}
    _save_lip_manifest(video_id, manifest)   # survives a server restart, so the pieces can still be joined

    def work(job):
        i, url = job
        last = None
        for attempt in (1, 2):
            try:
                def _remember(rid, i=i):
                    manifest["pieces"][str(i)] = rid
                    _save_lip_manifest(video_id, manifest)
                video_url = gen(portrait_url, url, on_submit=_remember, video_id=video_id)
                dest = out_dir / f"lip_chunk_{i}.mp4"
                _download_url(video_url, dest)
                _log(video_id, f"{label} piece {i} finished and downloaded")
                if on_progress:
                    try:
                        on_progress()
                    except Exception:
                        pass
                return i, dest
            except Exception as exc:
                last = exc
                _log(video_id, f"{label} piece {i} attempt {attempt} failed: {exc!r}")
        raise RuntimeError(f"{label} piece {i} failed twice: {last}")

    with ThreadPoolExecutor(max_workers=min(4, len(jobs))) as pool:
        done = sorted(pool.map(work, jobs))

    _log(video_id, f"{label} chunked: all {len(done)} pieces downloaded, joining them now")
    joined = _stitch_lip_pieces(done, out_dir)
    _log(video_id, f"{label} chunked: joined clip {_audio_duration(joined):.1f}s vs voiceover {total:.1f}s")
    return joined


# ── Credit pricing ────────────────────────────────────────────────────────────
def _credit_cost(model: str, num_scenes: int, seconds_per_scene: int = 5) -> int:
    price_map = {
        "minimax-h3-lite": 0.025, "minimax-turbo": 0.04, "minimax-h3": 0.08, "seedance": 0.05,
        "kling-v3": 0.08, "kling-v2": 0.06, "veo-3.1": 0.40,
        "veo-3.1-lite": 0.05, "wan-3.0": 0.20, "luma-ray3": 0.08,
    }
    pps = price_map.get(model, 0.08)
    return max(1, round(pps * seconds_per_scene * num_scenes / 0.01))


# ── Background generation job ─────────────────────────────────────────────────

def _run_generation(
    video_id: int,
    scenes: list,
    model: str,
    aspect_ratio: str,
    lora_style: str,
    lora_weights_url: str,        # fal LoRA weights URL (trained once per persona)
    lora_trigger_word: str,       # trigger token prepended to every Flux LoRA prompt
    voice_id: str,                # ElevenLabs voice id
    character_description: str,   # physical description for prompt prefix
    mode: str = "",               # "talking_head" enables lip sync pipeline
    voiceover_enabled: bool = True,  # cinematic: generate TTS narration per scene
    lipsync_quality: str = "",       # talking head: "premium" (Fabric) | "standard" (Kling Avatar)
    voice_settings: dict | None = None,  # ElevenLabs model / stability / similarity / speed
):
    from sqlmodel import Session as _Sess
    from ..db import engine

    out_dir = OUTPUT_DIR / f"video_{video_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    style_sfx = _style_suffix(lora_style)

    def _update(**kwargs):
        with _Sess(engine) as s:
            v = s.get(Video, video_id)
            if v:
                for k, val in kwargs.items():
                    setattr(v, k, val)
                s.add(v); s.commit()

    _ledger.d = {}
    _update(status="generating", progress=5)
    _log(video_id, f"_run_generation called (pid={os.getpid()}, thread={threading.get_ident()}): mode={mode!r} scenes={len(scenes) if scenes else 0} lora_weights_url={bool(lora_weights_url)} voice_id={voice_id!r}")

    scene_videos = []

    try:
        _log(video_id, "Entered try block")
        # ── Talking head: one portrait + full script audio → single video ──────
        if mode == "talking_head":
            _update(current_scene=0, progress=20)
            _log(video_id, "Talking head pipeline started")

            # Use first scene for portrait image and wardrobe/background prompt
            first = scenes[0] if scenes else {}
            wardrobe   = first.get("wardrobe", "")
            background = first.get("background", "")
            shot_type  = first.get("shot_type", "Medium shot")
            camera_dir = first.get("camera_dir", "To camera")
            trigger_prefix = f"{lora_trigger_word}, " if lora_trigger_word else ""
            char_prefix = f"{character_description}, " if character_description else ""
            outfit_note = f"wearing {wardrobe}, " if wardrobe else ""
            bg_note     = f"background: {background}, " if background else ""
            # For talking head, force direct eye contact and clean frontal framing
            # so Hedra has the best possible portrait to work with
            cam_note = "looking directly into the camera, direct eye contact, " if camera_dir == "To camera" else f"{camera_dir}, "
            portrait_prompt = f"{trigger_prefix}{shot_type}, {cam_note}{char_prefix}{outfit_note}{bg_note}sharp focus on face, {style_sfx}"
            _log(video_id, f"Portrait prompt: {portrait_prompt}")

            # Generate persona portrait image via LoRA, then immediately upload to R2
            # so the URL stays stable for Hedra (fal CDN URLs can expire in minutes)
            portrait_stable_url = None
            if lora_weights_url:
                try:
                    # Scale 1.0 (not the default 0.85): the face must match the trained persona
                    fal_portrait_url = _generate_scene_image_lora(lora_weights_url, portrait_prompt, aspect_ratio, 1.0)
                    _log(video_id, f"Portrait generated: {fal_portrait_url}")
                    # Download then re-upload to R2 for a permanent URL
                    portrait_local = out_dir / "portrait.jpg"
                    _download_url(fal_portrait_url, portrait_local)
                    r2_portrait_key = f"images/video_{video_id}/portrait.jpg"
                    stable = _upload_image_to_r2(portrait_local, r2_portrait_key)
                    portrait_stable_url = stable or fal_portrait_url  # fallback to fal URL if R2 fails
                    _log(video_id, f"Portrait stable URL: {portrait_stable_url}")
                except Exception as e:
                    _log(video_id, f"Portrait generation failed: {e}")
                    portrait_stable_url = None

            _update(current_scene=0, progress=40)

            # Stitch all voiceover_text into one full script audio
            full_script = " ".join(
                s.get("voiceover_text") or s.get("narration") or "" for s in scenes
            ).strip()
            _log(video_id, f"Full script ({len(full_script)} chars): {full_script[:200]}…")
            full_audio_path = out_dir / "full_voiceover.mp3"
            has_audio = bool(full_script) and _generate_voiceover(full_script, voice_id, full_audio_path, voice_settings)
            _log(video_id, f"Audio generated: {has_audio}, voice_id: {voice_id}")
            if has_audio:
                try:
                    _log(video_id, f"Voiceover: {len(full_script.split())} words, "
                                   f"{_audio_duration(full_audio_path):.1f}s, from {len(scenes)} script sentences")
                except Exception:
                    pass

            _update(current_scene=0, progress=55)

            final = out_dir / "final.mp4"
            if portrait_stable_url and has_audio:
                audio_public_url = _upload_audio_to_r2(full_audio_path, video_id)
                _log(video_id, f"Audio public URL: {audio_public_url}")
                if audio_public_url:
                    import fal_client as _fal
                    clip_url = None

                    # Talking head in short pieces from the SAME portrait (stops the face drifting over a long clip).
                    # Engine: per-video choice (premium = VEED Fabric, standard = Kling Avatar).
                    clip_url = None
                    fabric_clip_path = None
                    lip_engine = _talking_engine(lipsync_quality)
                    _log(video_id, f"Talking head quality={lipsync_quality or '(default ' + TALKING_HEAD_QUALITY + ')'} -> engine={lip_engine}")
                    try:
                        _log(video_id, f"Trying {'Kling Avatar' if lip_engine == 'kling' else 'VEED Fabric (' + FABRIC_RESOLUTION + ')'}, chunked, for talking head…")
                        _pieces_done = [0]
                        def _tick():   # moves the bar from 55% towards 85% as each piece finishes
                            _pieces_done[0] += 1
                            _update(progress=min(85, 55 + 6 * _pieces_done[0]))
                        fabric_clip_path = _fabric_talking_chunked(portrait_stable_url, full_audio_path, out_dir, video_id, lip_engine, on_progress=_tick)
                        _log(video_id, f"Talking head ({lip_engine}) succeeded: {fabric_clip_path}")
                    except Exception as e:
                        _log(video_id, f"Talking head ({lip_engine}) failed: {e}")
                        fabric_clip_path = None

                    # Fallback: Wav2Lip (image + audio)
                    if not fabric_clip_path:
                        try:
                            _log(video_id, "Trying Wav2Lip…")
                            _ledger_add("wav2lip_calls")
                            result = _fal_run(
                                "fal-ai/wav2lip",
                                {"face_image_url": portrait_stable_url, "audio_url": audio_public_url},
                                max_wait=TALKING_HEAD_PIECE_TIMEOUT, video_id=video_id,
                            )
                            _log(video_id, f"Wav2Lip raw result: {result}")
                            clip_url = (result.get("video") or {}).get("url") or result.get("url")
                            if not clip_url:
                                raise RuntimeError(f"No URL in result: {result}")
                            _log(video_id, f"Wav2Lip succeeded: {clip_url}")
                        except Exception as e:
                            _log(video_id, f"Wav2Lip failed: {e}")

                    if fabric_clip_path:
                        import shutil as _sh
                        _sh.copy2(str(fabric_clip_path), str(final))   # pieces keep their own synced audio
                    elif clip_url:
                        # Download result then extend to full audio duration
                        # (freeze-frame if model returned shorter clip)
                        lip_raw = out_dir / "lip_raw.mp4"
                        _download_url(clip_url, lip_raw)
                        try:   # diagnostic: is the lip-sync clip as long as the voiceover?
                            _lip_s = _audio_duration(lip_raw); _aud_s = _audio_duration(full_audio_path)
                            _log(video_id, f"Lip-sync clip {_lip_s:.1f}s vs voiceover {_aud_s:.1f}s")
                            if _lip_s < _aud_s - 1.5:
                                _log(video_id, "WARNING: lip-sync clip is SHORTER than the voiceover - "
                                               "the remainder will be a frozen frame")
                        except Exception:
                            pass
                        _merge_av(lip_raw, full_audio_path, final)
                    else:
                        # Last resort: I2V + audio merge, no lip sync
                        _log(video_id, "All lip sync failed — I2V + audio merge")
                        raw_clip = _generate_clip_i2v(portrait_stable_url, portrait_prompt, 5, aspect_ratio, model)
                        _download_url(raw_clip, out_dir / "portrait_raw.mp4")
                        _merge_av(out_dir / "portrait_raw.mp4", full_audio_path, final)
                else:
                    # No R2 public URL — animate + merge locally
                    _log(video_id, "No R2 public URL — using I2V + local audio merge")
                    clip_url = _generate_clip_i2v(portrait_stable_url, portrait_prompt, 5, aspect_ratio, model)
                    _download_url(clip_url, out_dir / "portrait_raw.mp4")
                    _merge_av(out_dir / "portrait_raw.mp4", full_audio_path, final)
            elif has_audio:
                # No portrait — T2V + merge audio
                _log(video_id, "No portrait — using T2V + audio merge")
                clip_url = _generate_clip_t2v(portrait_prompt, 5, aspect_ratio, model)
                _download_url(clip_url, out_dir / "portrait_raw.mp4")
                _merge_av(out_dir / "portrait_raw.mp4", full_audio_path, final)
            else:
                raise RuntimeError("Talking head: no audio generated")

            _update(progress=95)
            _ledger_summary(video_id, "talking head")
            total_secs = int(_audio_duration(full_audio_path)) or 30
            r2_key = f"videos/video_{video_id}/final.mp4"
            try:
                public_url = _upload_to_r2(final, r2_key)
            except Exception:
                public_url = str(final)
            _update(status="done", progress=100, output_path=public_url,
                    duration_sec=total_secs, finished_at=datetime.utcnow(),
                    credits_used=_credit_cost(model, 1, total_secs))
            return

        # ── Lifestyle flag: scenes from lifestyle_script_writer carry scene_location ─
        # Each scene: its own Flux LoRA image + its own voiceover -> VEED Fabric talking clip
        is_lifestyle = any(bool((s.get("scene_location") or "").strip()) for s in scenes)   # a blank key must not switch lifestyle mode on
        # Vlog scenes: silent footage + voiceover on top. No lip sync, no Fabric, host may move or look away.
        is_vlog = any(bool(s.get("vlog")) for s in scenes)

        # NOTE: every scene gets its OWN Flux LoRA image below (trigger word + LoRA weights).
        # Nothing is inherited from scene 1. The old unused 'canonical face' image was removed.

        if is_vlog:
            _log(video_id, f"Vlog pipeline: {len(scenes)} scenes | per-scene Flux LoRA -> {model} image-to-video + voiceover (no lip sync)")
        elif is_lifestyle:
            # Lifestyle pipeline: Wan LoRA I2V (face locked natively via LoRA weights) →
            # LatentSync for lip sync. PixVerse swap no longer needed.
            _log(video_id, f"Lifestyle pipeline: {len(scenes)} scenes | per-scene Flux LoRA -> VEED Fabric ({FABRIC_RESOLUTION})")

        # ── Standard multi-scene pipeline (handles both cinematic and lifestyle) ──
        for i, scene in enumerate(scenes):
            if _is_cancelled(video_id):   # video deleted or cancelled: stop before paying for another scene
                _log(video_id, f"Cancelled/deleted - stopped before scene {i}; no further clips generated")
                return
            progress = 10 + int(75 * i / len(scenes))
            _update(current_scene=i, progress=progress)

            duration    = 5  # 5s clips; Kling I2V face drift minimal at this length
            visual_desc = scene.get("visual_description") or scene.get("prompt") or ""
            voiceover   = scene.get("voiceover_text") or scene.get("narration") or ""
            wardrobe    = scene.get("wardrobe", "")
            background  = scene.get("background", "")
            shot_type   = scene.get("shot_type", "")
            camera_dir  = scene.get("camera_dir", "")
            scene_note  = scene.get("scene_note", "")

            trigger_prefix = f"{lora_trigger_word}, " if lora_trigger_word else ""
            char_prefix  = f"{character_description}, " if character_description else ""
            outfit_note  = f"wearing {wardrobe}, " if wardrobe else ""
            bg_note      = f"background: {background}, " if background else ""
            shot_note    = f"{shot_type}, " if shot_type else ""
            cam_note     = f"{camera_dir}, " if camera_dir else ""
            extra_note   = f"{scene_note}, " if scene_note else ""
            # #1 FIX: add natural speed hint to prevent slow-motion output
            speed_hint   = "natural movement speed, real-time motion, "
            # Lifestyle: precise framing for both Kling motion and LatentSync lip sync
            # - 3/4 angle facing camera: natural, not stiff, mouth clearly visible
            # - Waist-up: face large enough for LatentSync to track and sync lips
            # - Slight turn toward camera: looks natural, not a passport photo
            # - Mouth slightly open/talking: primes LatentSync to expect speech
            lipsync_hint = (
                "medium shot from the waist up, person standing or seated still, "
                "facing the camera almost straight on with only a slight three-quarter angle, "
                "head upright and level, eyes toward the lens, face large and sharp, "
                "mouth relaxed and slightly open as if mid-sentence, "
            ) if (is_lifestyle and not is_vlog) else ""
            bg_activity  = (
                "busy luxury setting, well-dressed people softly out of focus far behind the person, "
            ) if (is_lifestyle and not is_vlog) else ""
            # trigger_prefix MUST come first — activates the LoRA trained face
            empty_scene = _is_empty_scene(visual_desc) and not lora_weights_url
            if empty_scene:
                full_prompt = f"{speed_hint}{_empty_scene_prompt(visual_desc)}, {EMPTY_SCENE_STYLE}"
            else:
                # No persona = no brand look: the default "Cinematic Gold" (luxury, golden hour) pulls in
                # glamorous, off-brief people, so use a neutral look unless a persona or lifestyle script is in play.
                scene_style = style_sfx if (lora_weights_url or is_lifestyle) else "natural light, realistic, true-to-life colours, cinematic"
                full_prompt = f"{trigger_prefix}{lipsync_hint}{speed_hint}{char_prefix}{outfit_note}{bg_activity}{visual_desc}, {scene_style}"
            _log(video_id, f"Scene {i} prompt sent to model ({'empty room' if empty_scene else 'with people'}): {full_prompt[:600]}")
            # Lifestyle faces need a stronger LoRA pull than the default 0.85
            img_lora_scale = 1.0 if is_lifestyle else 0.85

            ref_url = (scene.get("reference_image_url") or "").strip() if isinstance(scene, dict) else ""
            multi_refs = [u for u in (scene.get("reference_image_urls") or []) if isinstance(u, str) and u.strip()] if isinstance(scene, dict) else []
            if multi_refs and len(multi_refs) < 2:
                ref_url, multi_refs = multi_refs[0], []   # one picture: normal image-to-video
            if len(multi_refs) >= 2:
                scene_img_url = None
                _log(video_id, f"Scene {i} uses {len(multi_refs)} reference images (multi-reference clip)")
            elif ref_url:
                scene_img_url = ref_url   # user-supplied reference picture: animate it instead of generating a face
                _log(video_id, f"Scene {i} uses the supplied reference image")
            elif lora_weights_url:
                try:
                    scene_img_url = _generate_scene_image_lora(lora_weights_url, full_prompt, aspect_ratio, img_lora_scale)
                    _log(video_id, f"Scene {i} LoRA image OK")
                except Exception as lora_exc:
                    # #2 FIX: log LoRA failures so we can diagnose which scenes fail
                    _log(video_id, f"Scene {i} LoRA image FAILED: {lora_exc} — retrying once")
                    try:
                        scene_img_url = _generate_scene_image_lora(lora_weights_url, full_prompt, aspect_ratio, img_lora_scale)
                        _log(video_id, f"Scene {i} LoRA image OK on retry")
                    except Exception as retry_exc:
                        _log(video_id, f"Scene {i} LoRA retry also failed: {retry_exc} — using T2V fallback (no face lock)")
                        scene_img_url = None
            else:
                # No LoRA configured — T2V will produce a random face, NOT the persona
                _log(video_id, f"Scene {i} WARNING: no lora_weights_url — video will NOT use persona face. "
                               f"Ensure persona_id is sent and persona.lora_weights_url is set.")
                scene_img_url = None

            # Auto-generate narration if voiceover is on but scene has none
            if voiceover_enabled and not voiceover:
                voiceover = _auto_narrate(visual_desc, i, len(scenes))
                if voiceover:
                    _log(video_id, f"Scene {i} auto-narration: {voiceover[:80]}…")

            audio_path  = out_dir / f"scene_{i}_audio.mp3"
            scene_final = out_dir / f"scene_{i}.mp4"
            has_audio   = voiceover_enabled and voiceover and _generate_voiceover(voiceover, voice_id, audio_path, voice_settings)
            raw_video   = out_dir / f"scene_{i}_raw.mp4"

            _log(video_id, f"Scene {i} LoRA image URL: {scene_img_url}")

            if True:   # every scene is generated here (clip from image or text); Fabric lip-sync only when is_lifestyle
                # ── Lifestyle: this scene's own LoRA image + this scene's voiceover -> VEED Fabric ──
                # Fabric animates the LoRA image itself, so the face IS the LoRA face, and the mouth
                # is generated from the audio. The clip is exactly as long as the voiceover.
                scene_done = False
                if is_lifestyle and scene_img_url and has_audio and not is_vlog:
                    try:
                        audio_public_url = _upload_audio_to_r2(audio_path, video_id)
                        if not audio_public_url:
                            raise RuntimeError("could not upload audio to a public URL")
                        _log(video_id, f"Scene {i} Fabric ({FABRIC_RESOLUTION}): image + voiceover -> talking clip…")
                        _ledger_add("fabric_seconds", _audio_duration(audio_path))
                        fabric_url = _generate_fabric_talking(scene_img_url, audio_public_url)
                        _download_url(fabric_url, scene_final)
                        _log(video_id, f"Scene {i} Fabric OK")
                        scene_done = True
                    except Exception as fab_exc:
                        _log(video_id, f"Scene {i} Fabric failed: {fab_exc} — falling back to {model} + audio merge")

                if not scene_done:
                    # Fallback: animate with the selected video model, lay the audio over it (no lip sync)
                    if len(multi_refs) >= 2:
                        clip_url = _generate_clip_multiref(multi_refs, visual_desc or full_prompt, duration, aspect_ratio)
                    elif scene_img_url:
                        clip_url = _generate_clip_i2v(scene_img_url, full_prompt, duration, aspect_ratio, model,
                                                      negative_prompt=(VLOG_NEGATIVE if is_vlog else ""))
                    else:
                        clip_url = _generate_clip_t2v(full_prompt, duration, aspect_ratio, model,
                                                      negative_prompt=(EMPTY_SCENE_NEGATIVE if empty_scene else ("" if (lora_weights_url or is_lifestyle) else SOLO_SCENE_NEGATIVE)))
                    _download_url(clip_url, raw_video)
                    if has_audio:
                        _merge_av_cinematic(raw_video, audio_path, scene_final)
                    else:
                        import shutil
                        shutil.copy2(str(raw_video), str(scene_final))

            elif has_audio:
                # Regular cinematic: audio track laid over clip, no lip sync
                _merge_av_cinematic(raw_video, audio_path, scene_final)
            else:
                scene_final = raw_video

            scene_videos.append(str(scene_final))

        # ── Step D: Stitch all scenes ─────────────────────────────────────
        # IMPORTANT: re-encode every scene to identical codec before concat.
        # Mixing raw I2V clips (various encoders) with LatentSync/libx264 clips
        # causes -c copy concat to silently truncate at the first codec mismatch.
        _update(progress=88)
        norm_videos = []
        for idx, sv in enumerate(scene_videos):
            norm_path = out_dir / f"scene_{idx}_norm.mp4"
            ret = os.system(
                f'ffmpeg -y -i "{sv}" '
                f'-c:v libx264 -preset fast -crf 20 '
                f'-c:a aac -ar 44100 -ac 2 '
                f'-vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" '
                f'"{norm_path}" -loglevel error'
            )
            if ret == 0 and norm_path.exists() and norm_path.stat().st_size > 0:
                norm_videos.append(str(norm_path))
            else:
                _log(video_id, f"Normalize scene {idx} failed (ret={ret}), using original")
                norm_videos.append(sv)

        _update(progress=90)
        concat_file = out_dir / "concat.txt"
        concat_file.write_text("\n".join(f"file '{p}'" for p in norm_videos))
        final = out_dir / "final.mp4"
        os.system(
            f'ffmpeg -y -f concat -safe 0 -i "{concat_file}" -c copy "{final}" -loglevel error'
        )

        total_secs = sum(int(s.get("duration", 5)) for s in scenes)
        try:   # Fabric clips are as long as each voiceover, so measure the real length
            total_secs = int(round(_audio_duration(final))) or total_secs
        except Exception:
            pass

        _ledger_summary(video_id, "lifestyle/cinematic")

        # ── Step E: Upload to R2 ──────────────────────────────────────────
        r2_key = f"videos/video_{video_id}/final.mp4"
        try:
            public_url = _upload_to_r2(final, r2_key)
        except Exception:
            public_url = str(final)

        _update(
            status="done", progress=100,
            output_path=public_url,
            duration_sec=total_secs,
            finished_at=datetime.utcnow(),
            credits_used=_credit_cost(model, len(scenes)),
        )

    except Exception as exc:
        import traceback
        _log(video_id, f"PIPELINE ERROR: {exc}\n{traceback.format_exc()}")
        _ledger_summary(video_id, "ended in error")
        try:
            _update(status="error", error=str(exc), finished_at=datetime.utcnow())
        except Exception as exc2:   # never leave the video "generating" forever because the error write failed
            _log(video_id, f"Could not save the error with _update ({exc2!r}); using the fallback")
            _mark_failed(video_id, str(exc))


# ── Routes ────────────────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    title:                str
    niche:                str
    model:                str           = "kling-v3"
    visual_style:         str           = "Cinematic Gold"
    aspect_ratio:         str           = "9:16"
    script_id:            Optional[int] = None
    persona_id:           Optional[int] = None
    skill_sheet:          Optional[str] = None
    character_description: Optional[str] = None  # from selected skill sheet character_line
    location:             Optional[str] = None
    situation:            Optional[str] = None
    scenes:               Optional[list] = None   # pre-generated scenes from frontend
    # Talking-head shot direction
    shot_setup:           Optional[list] = None   # [{index, shot_type, camera_dir, note}, …]
    wardrobe:             Optional[str]  = None   # outfit description
    background:           Optional[str]  = None   # setting description
    script_text:          Optional[str]  = None   # full chosen script (talking head)
    voice_id:             Optional[str]  = None   # ElevenLabs voice override
    voice_settings:       Optional[dict] = None   # {model_id, stability, similarity_boost, speed}
    mode:                 Optional[str]  = None
    voiceover_enabled:    bool           = True   # cinematic: generate TTS narration per scene
    num_scenes:           int            = 4       # lifestyle: how many scenes to generate (2-6)
    lipsync_quality:      Optional[str]  = None    # talking head: "premium" (VEED Fabric) or "standard" (Kling Avatar, cheaper)
    reference_image_url:  Optional[str]  = None    # picture every scene starts from (keeps a character consistent)
    reference_image_urls: Optional[list] = None    # 2+ pictures (e.g. cat and dog): used together in every scene


class ReferenceImageUpload(BaseModel):
    image_base64: str            # raw base64 or a data: URL
    filename: Optional[str] = "reference.png"


@router.post("/reference-image")
def upload_reference_image(body: ReferenceImageUpload, user: User = Depends(get_current_user)):
    """Store a reference picture and return a public URL to send as reference_image_url."""
    import base64, io, uuid
    raw = body.image_base64.split(",", 1)[1] if body.image_base64.startswith("data:") else body.image_base64
    try:
        data = base64.b64decode(raw, validate=False)
    except Exception:
        raise HTTPException(400, "Could not read the image")
    if not data or len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "Image must be under 8 MB")
    tmp_dir = OUTPUT_DIR / "reference_images"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    path = tmp_dir / f"ref_{user.id}_{uuid.uuid4().hex[:10]}.jpg"
    try:
        from PIL import Image as _Img   # the upload helper labels files as JPEG, so convert to match
        _Img.open(io.BytesIO(data)).convert("RGB").save(path, "JPEG", quality=92)
    except Exception:
        path.write_bytes(data)
    url = _upload_image_to_r2(path, f"reference/{user.id}/{path.name}")
    if not url:
        raise HTTPException(500, "Image storage is not configured")
    return {"url": url}


@router.post("")
def start_generation(
    body: GenerateRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    # ── Duplicate-submit guard ────────────────────────────────────────────────
    # A double-click, or the browser retrying a slow request, would otherwise start a second
    # FULL paid generation of the same video. If the same user already started a video with
    # the same title/persona/model in the last 3 minutes and it is still running, reuse it.
    from datetime import timedelta
    recent = session.exec(
        select(Video).where(
            Video.user_id == user.id,
            Video.title == body.title,
            Video.persona_id == body.persona_id,
            Video.model == body.model,
            Video.status.in_(["pending", "generating"]),
            Video.created_at >= datetime.utcnow() - timedelta(minutes=3),
        )
    ).first()
    if recent:
        print(f"[videos] duplicate submit ignored - reusing video {recent.id}", flush=True)
        return {"video_id": recent.id, "status": recent.status, "credits_deducted": 0, "duplicate": True}

    # ── Resolve scenes ────────────────────────────────────────────────────────
    scenes = []

    if body.mode == "talking_head" and body.script_text:
        # Build 4 scenes from the chosen script + per-scene shot directions
        import re as _re
        sentences = [s.strip() for s in _re.split(r"(?<=[.!?])\s+", body.script_text) if s.strip()]
        shot_setup = body.shot_setup or []
        for i, sentence in enumerate(sentences):
            shot = shot_setup[i] if i < len(shot_setup) else {}
            scenes.append({
                "visual_description": sentence,
                "voiceover_text":     sentence,
                "duration":           5,
                "shot_type":          shot.get("shot_type", "Medium shot"),
                "camera_dir":         shot.get("camera_dir", "To camera"),
                "scene_note":         shot.get("note", ""),
                "wardrobe":           body.wardrobe or "",
                "background":         body.background or "",
            })
        # Keep EVERY sentence: the talking head voices the whole script as one audio track.
        # (An earlier version cut this list to 4 scenes, which silently dropped everything after
        # the first 4 sentences - a 66s script came out as ~22s.)
        if not scenes:
            raise HTTPException(400, "The script is empty - nothing to voice.")

    elif body.scenes:
        scenes = body.scenes

    elif body.script_id:
        script = session.get(Script, body.script_id)
        if not script or script.user_id != user.id:
            raise HTTPException(404, "Script not found")
        scenes = json.loads(script.scenes_json)

    elif body.skill_sheet:
        PIPELINE_ROOT = Path(os.getenv("PIPELINE_ROOT", Path(__file__).parents[3]))
        SKILL_DIR     = Path(os.getenv("SKILL_DIR", PIPELINE_ROOT))
        raw_sheet     = body.skill_sheet.strip()
        # The skill-sheet box may hold a FILE NAME (uploaded sheet) or the TEXT itself (typed/pasted).
        looks_like_name = ("\n" not in raw_sheet) and raw_sheet.lower().endswith((".txt", ".md")) and len(raw_sheet) < 200
        skill_text_in = ""
        if looks_like_name:
            sheet_path = SKILL_DIR / raw_sheet
            if not sheet_path.exists():
                raise HTTPException(400, f"Skill sheet not found: {body.skill_sheet}")
            skill_text_in = ""   # a file: not a brief
        else:
            import tempfile as _tf
            with _tf.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as _tfh:
                _tfh.write(raw_sheet)
                sheet_path = Path(_tfh.name)
            skill_text_in = raw_sheet
        if str(PIPELINE_ROOT) not in sys.path:
            sys.path.insert(0, str(PIPELINE_ROOT))
            sys.path.insert(0, str(PIPELINE_ROOT / "cinematic"))
        if looks_like_name:
            sk_mode = (
                "comedy"    if "comedy"    in body.skill_sheet else
                "lifestyle" if "lifestyle" in body.skill_sheet or "elite" in body.skill_sheet else
                "cinematic"
            )
        else:   # pasted text: decide from its content, same keywords as the /scripts route
            _head = raw_sheet[:2000].lower()
            sk_mode = "lifestyle" if any(kw in _head for kw in (
                "private jet", "private aviation", "superyacht", "yacht", "f1", "formula 1",
                "paddock", "helicopter", "michelin", "penthouse", "luxury estate",
                "lifestyle", "elite", "extravagance")) else "cinematic"
        print(f"[videos] skill_sheet={'<text %d chars>' % len(raw_sheet) if not looks_like_name else body.skill_sheet!r} → sk_mode={sk_mode!r}", flush=True)
        try:
            from pipeline.lifestyle_script_writer import vlog_brief_from, write_vlog_script
        except ImportError:
            from mediahouz.pipeline.lifestyle_script_writer import vlog_brief_from, write_vlog_script
        try:
            from pipeline.cooking_script_writer import is_cooking_sheet, write_cooking_script
        except ImportError:
            from mediahouz.pipeline.cooking_script_writer import is_cooking_sheet, write_cooking_script
        _cook_text = raw_sheet if not looks_like_name else sheet_path.read_text(encoding="utf-8", errors="ignore")
        _is_cook = sk_mode != "comedy" and is_cooking_sheet(_cook_text)
        _vlog_brief = "" if (sk_mode == "comedy" or _is_cook) else vlog_brief_from(body.situation or "", skill_text_in)
        if _is_cook:
            _cp = session.get(Persona, body.persona_id) if body.persona_id else None
            if _cp and _cp.user_id != user.id:
                _cp = None
            print("[videos] Cooking skill sheet -> write_cooking_script", flush=True)
            try:
                scenes = write_cooking_script(
                    _cook_text,
                    situation=body.situation or "",
                    num_scenes=max(2, min(int(body.num_scenes or 5), 6)),
                    character_description=(body.character_description or (_cp.character_description if _cp else "")),
                    voice_tone=(_cp.voice_tone if _cp else ""),
                )
            except ValueError as exc:
                raise HTTPException(400, str(exc))
        elif _vlog_brief:
            _vp = session.get(Persona, body.persona_id) if body.persona_id else None
            if _vp and _vp.user_id != user.id:
                _vp = None
            print("[videos] Vlog brief detected -> write_vlog_script", flush=True)
            try:
                scenes = write_vlog_script(
                    _vlog_brief,
                    num_scenes=max(2, min(int(body.num_scenes or 4), 6)),
                    character_description=(body.character_description or (_vp.character_description if _vp else "")),
                    voice_tone=(_vp.voice_tone if _vp else ""),
                )
            except ValueError as exc:
                raise HTTPException(400, str(exc))
        elif sk_mode == "comedy":
            from comedy_script_writer import write_comedy_script
            scenes = write_comedy_script(sheet_path, situation=body.situation or "")
        elif sk_mode == "lifestyle":
            try:
                from pipeline.lifestyle_script_writer import write_lifestyle_script
            except ImportError:
                from mediahouz.pipeline.lifestyle_script_writer import write_lifestyle_script
            num_scenes = max(2, min(int(body.num_scenes or 4), 6))
            scenes = write_lifestyle_script(sheet_path, situation=body.situation or "", num_scenes=num_scenes)
        else:
            from skill_script_writer import write_skill_script
            scenes = write_skill_script(sheet_path, location=body.location or "")
    else:
        raise HTTPException(400, "Provide script_id, skill_sheet, or scenes")

    # ── Resolve persona → lora_style, lora_weights_url, voice, character desc ──
    lora_style            = body.visual_style or "Cinematic Gold"
    lora_weights_url      = ""
    lora_trigger_word     = ""   # trigger token used in Flux LoRA prompts
    voice_id              = DEFAULT_VOICE_ID
    character_description = ""

    if body.persona_id:
        persona = session.get(Persona, body.persona_id)
        if persona and persona.user_id == user.id:
            lora_style = persona.lora_style or lora_style
            if getattr(persona, "lora_weights_url", None):
                lora_weights_url = persona.lora_weights_url
            if getattr(persona, "lora_trigger_word", None):
                lora_trigger_word = persona.lora_trigger_word
            # No stored trigger word: send none. (Deriving it from the weights file name put
            # junk like "..._soute_v1.safetensors" into every prompt.) Tests show the LoRA
            # still applies, because the character description does the work.
            if getattr(persona, "character_description", None):
                character_description = persona.character_description
            if getattr(persona, "elevenlabs_voice_id", None):
                voice_id = persona.elevenlabs_voice_id

    # Skill-sheet character_line overrides the persona's generic character_description
    # when the user explicitly picked a sheet in the Create flow.
    if body.character_description:
        character_description = body.character_description

    # Voice override from frontend (user picked in Voiceover step)
    if body.voice_id:
        voice_id = body.voice_id

    # ── Cost is billed directly by fal.ai — no internal credit deduction ────
    # Talking head is one portrait + one audio track, so it is one "scene" for cost purposes
    # ── Only generate scenes that actually have text ───────────────────────────
    # A scene whose prompt was deleted/emptied in the UI can still arrive here as a blank entry;
    # sent to the video model it produces a random clip (and costs credits). Drop those.
    def _scene_text(sc):
        if isinstance(sc, str):
            return sc.strip()
        if isinstance(sc, dict):
            return str(sc.get("visual_description") or sc.get("prompt") or sc.get("voiceover_text") or sc.get("narration") or "").strip()
        return ""
    if body.reference_image_url:
        for _sc in scenes:
            if isinstance(_sc, dict):
                _sc.setdefault("reference_image_url", body.reference_image_url)
    if body.reference_image_urls:
        for _sc in scenes:
            if isinstance(_sc, dict):
                _sc.setdefault("reference_image_urls", list(body.reference_image_urls))
    _before = len(scenes)
    scenes = [sc for sc in scenes if _scene_text(sc)]
    scenes = [({"visual_description": sc} if isinstance(sc, str) else sc) for sc in scenes]
    if body.reference_image_url:
        for _sc in scenes:
            _sc.setdefault("reference_image_url", body.reference_image_url)
    if body.reference_image_urls:
        for _sc in scenes:
            _sc.setdefault("reference_image_urls", list(body.reference_image_urls))
    if _before != len(scenes):
        print(f"[videos] dropped {_before - len(scenes)} blank scene(s); generating {len(scenes)}", flush=True)
    if not scenes:
        raise HTTPException(400, "No scene text to generate - every scene is empty.")

    cost = _credit_cost(body.model, 1 if body.mode == "talking_head" else len(scenes))   # display / record only

    # ── Create video record ───────────────────────────────────────────────────
    video = Video(
        user_id=user.id,
        script_id=body.script_id,
        persona_id=body.persona_id,
        title=body.title,
        niche=body.niche,
        model=body.model,
        visual_style=lora_style,
        aspect_ratio=body.aspect_ratio,
        total_scenes=1 if body.mode == "talking_head" else len(scenes),
        credits_used=cost,
    )
    session.add(video); session.commit(); session.refresh(video)

    # ── Fire background thread ────────────────────────────────────────────────
    thread = threading.Thread(
        target=_run_generation,
        args=(
            video.id, scenes, body.model, body.aspect_ratio,
            lora_style, lora_weights_url, lora_trigger_word, voice_id, character_description,
            body.mode or "",
            body.voiceover_enabled,
            (body.lipsync_quality or "").strip().lower(),
            body.voice_settings,
        ),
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
        "video_id":      video.id,
        "status":        video.status,
        "progress":      video.progress,
        "current_scene": video.current_scene,
        "total_scenes":  video.total_scenes,
        "output_path":   video.output_path,
        "duration_sec":  video.duration_sec,
        "error":         video.error,
        "created_at":    video.created_at,
        "finished_at":   video.finished_at,
    }


@router.get("")
def list_videos(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    videos = session.exec(
        select(Video).where(Video.user_id == user.id).order_by(Video.created_at.desc())
    ).all()
    return [
        {
            "video_id":    v.id,
            "title":       v.title,
            "niche":       v.niche,
            "model":       v.model,
            "visual_style": v.visual_style,
            "status":      v.status,
            "progress":    v.progress,
            "persona_id":  v.persona_id,
            "duration_sec": v.duration_sec,
            "credits_used": v.credits_used,
            "output_path": v.output_path,
            "created_at":  v.created_at,
        }
        for v in videos
    ]


@router.get("/latest/log")
def latest_video_log(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """Return generation log for the most recently created video."""
    video = session.query(Video).filter(Video.user_id == user.id).order_by(Video.id.desc()).first()
    if not video:
        return {"log": "No videos found."}
    log_path = OUTPUT_DIR / f"video_{video.id}" / "generation.log"
    if not log_path.exists():
        return {"log": f"Video {video.id} has no log yet.", "video_id": video.id}
    lines = log_path.read_text().splitlines()
    return {"video_id": video.id, "log": "\n".join(lines[-200:])}


@router.get("/{video_id}/log")
def video_log(video_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """Return generation log for debugging (last 200 lines)."""
    video = session.get(Video, video_id)
    if not video or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    log_path = OUTPUT_DIR / f"video_{video_id}" / "generation.log"
    if not log_path.exists():
        return {"log": "No log file found — video may not have started yet."}
    lines = log_path.read_text().splitlines()
    return {"log": "\n".join(lines[-200:])}


@router.post("/{video_id}/cancel")
def cancel_video(video_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    video = session.get(Video, video_id)
    if not video or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    if video.status == "generating":
        video.status, video.error, video.finished_at = "cancelled", "Cancelled by user", datetime.utcnow()
        session.add(video); session.commit()
    return {"cancelled": video_id, "status": video.status}


@router.delete("/{video_id}")
def delete_video(video_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    video = session.get(Video, video_id)
    if not video or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    session.delete(video); session.commit()
    return {"deleted": video_id}
