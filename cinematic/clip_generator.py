"""
cinematic/clip_generator.py
Generates individual video clips from scene objects.
Supports multiple AI video models via FAL, Runway and Luma APIs.
"""

from __future__ import annotations
import os
import time
import requests
from pathlib import Path
from typing import Dict, Any, Optional

import fal_client

# ---------------------------------------------------------------------------
# Model registry — every supported model and its routing config
# ---------------------------------------------------------------------------

MODEL_REGISTRY: Dict[str, Dict[str, Any]] = {

    # ── FAST TIER ──────────────────────────────────────────────────────────
    "minimax-turbo": {
        "name":        "MiniMax H3 Max Turbo",
        "tier":        "fast",
        "api":         "fal",
        "fal_id":      "minimax/h3-max-turbo/text-to-video",
        "max_duration": 6,
        "supports_i2v": False,
        "price_per_sec": 0.03,
    },

    # ── BALANCED TIER ──────────────────────────────────────────────────────
    "minimax-h3": {
        "name":        "MiniMax H3 Max",
        "tier":        "balanced",
        "api":         "fal",
        "fal_id":      "minimax/h3-max/text-to-video",
        "max_duration": 6,
        "supports_i2v": False,
        "price_per_sec": 0.04,
    },
    "seedance": {
        "name":        "Seedance 2.5",
        "tier":        "balanced",
        "api":         "fal",
        "fal_id":      "bytedance/seedance-2.5/text-to-video",
        "max_duration": 6,
        "supports_i2v": True,
        "price_per_sec": 0.05,
    },
    "kling-v3": {
        "name":        "Kling v3 Pro",
        "tier":        "balanced",
        "api":         "fal",
        "fal_id":      "fal-ai/kling-video/v3/pro/text-to-video",
        "fal_id_i2v":  "fal-ai/kling-video/v3/pro/image-to-video",
        "max_duration": 6,
        "supports_i2v": True,
        "price_per_sec": 0.08,
    },

    # ── PREMIUM TIER ───────────────────────────────────────────────────────
    "veo-3.1": {
        "name":        "Veo 3.1",
        "tier":        "premium",
        "api":         "fal",
        "fal_id":      "fal-ai/veo3.1",
        "max_duration": 8,
        "supports_i2v": True,
        "price_per_sec": 0.40,
        "has_audio":   True,
    },
    "veo-3.1-lite": {
        "name":        "Veo 3.1 Lite",
        "tier":        "premium",
        "api":         "fal",
        "fal_id":      "fal-ai/veo3.1/lite",
        "max_duration": 8,
        "supports_i2v": False,
        "price_per_sec": 0.05,
        "has_audio":   True,
    },
    "wan-3.0": {
        "name":        "Wan 3.0",
        "tier":        "premium",
        "api":         "fal",
        "fal_id":      "alibaba/wan-3.0-prime/reference-to-video",
        "max_duration": 30,
        "supports_i2v": True,
        "price_per_sec": 0.20,
    },
    "runway-gen4": {
        "name":        "Runway Gen-4.5",
        "tier":        "premium",
        "api":         "runway",
        "runway_model": "gen4_turbo",
        "max_duration": 10,
        "supports_i2v": True,
        "price_per_sec": 0.07,
    },
    "luma-ray3": {
        "name":        "Luma Ray 3.2",
        "tier":        "premium",
        "api":         "luma",
        "luma_model":  "ray-3-2",
        "max_duration": 20,
        "supports_i2v": True,
        "price_per_sec": 0.08,
    },
}

# Default model — can be overridden per-call or via env var
DEFAULT_MODEL = os.getenv("VIDEO_MODEL", "kling-v3")

# API keys
FAL_KEY     = os.getenv("FAL_KEY", "")
RUNWAY_KEY  = os.getenv("RUNWAY_API_KEY", "")
LUMA_KEY    = os.getenv("LUMA_API_KEY", "")


# ---------------------------------------------------------------------------
# FAL generator
# ---------------------------------------------------------------------------

def _generate_fal(
    scene: Dict[str, Any],
    model_cfg: Dict[str, Any],
    output_dir: Path,
    aspect_ratio: str = "9:16",
    reference_image_url: Optional[str] = None,
) -> Path:
    """Call FAL AI and download the resulting clip."""
    fal_id = model_cfg["fal_id"]

    # If image-to-video variant exists and a reference image is supplied, use it
    if reference_image_url and model_cfg.get("supports_i2v") and model_cfg.get("fal_id_i2v"):
        fal_id = model_cfg["fal_id_i2v"]

    duration = min(
        int(scene.get("duration", 5)),
        model_cfg["max_duration"]
    )

    payload: Dict[str, Any] = {
        "prompt":       scene["visual_prompt"],
        "duration":     str(duration),
        "aspect_ratio": aspect_ratio,
    }
    if reference_image_url and model_cfg.get("supports_i2v"):
        payload["image_url"] = reference_image_url

    result = fal_client.subscribe(
        fal_id,
        arguments=payload,
        with_logs=False,
    )

    video_url = result["video"]["url"]
    clip_path = output_dir / f"scene_{scene['index']:02d}.mp4"
    _download(video_url, clip_path)
    return clip_path


# ---------------------------------------------------------------------------
# Runway generator
# ---------------------------------------------------------------------------

def _generate_runway(
    scene: Dict[str, Any],
    model_cfg: Dict[str, Any],
    output_dir: Path,
    aspect_ratio: str = "9:16",
    reference_image_url: Optional[str] = None,
) -> Path:
    """Call Runway ML API and download the resulting clip."""
    if not RUNWAY_KEY:
        raise EnvironmentError("RUNWAY_API_KEY is not set. Add it to your .env file.")

    headers = {
        "Authorization": f"Bearer {RUNWAY_KEY}",
        "Content-Type": "application/json",
        "X-Runway-Version": "2024-11-06",
    }

    # Map aspect ratio to Runway ratio string
    ratio_map = {"9:16": "720:1280", "16:9": "1280:720", "1:1": "768:768"}
    runway_ratio = ratio_map.get(aspect_ratio, "720:1280")

    duration = min(int(scene.get("duration", 5)), model_cfg["max_duration"])
    # Runway only supports 5 or 10 seconds
    duration = 10 if duration > 5 else 5

    payload: Dict[str, Any] = {
        "model":        model_cfg["runway_model"],
        "promptText":   scene["visual_prompt"],
        "ratio":        runway_ratio,
        "duration":     duration,
    }
    if reference_image_url and model_cfg.get("supports_i2v"):
        payload["promptImage"] = [{"uri": reference_image_url, "position": "first"}]

    # Submit generation
    resp = requests.post(
        "https://api.dev.runwayml.com/v1/image_to_video",
        json=payload,
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    task_id = resp.json()["id"]

    # Poll until complete
    for _ in range(120):
        time.sleep(5)
        poll = requests.get(
            f"https://api.dev.runwayml.com/v1/tasks/{task_id}",
            headers=headers,
            timeout=15,
        )
        poll.raise_for_status()
        data = poll.json()
        status = data.get("status")
        if status == "SUCCEEDED":
            video_url = data["output"][0]
            clip_path = output_dir / f"scene_{scene['index']:02d}.mp4"
            _download(video_url, clip_path)
            return clip_path
        if status in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Runway task {task_id} failed: {data.get('failure','unknown')}")

    raise TimeoutError(f"Runway task {task_id} did not complete within 10 minutes")


# ---------------------------------------------------------------------------
# Luma generator
# ---------------------------------------------------------------------------

def _generate_luma(
    scene: Dict[str, Any],
    model_cfg: Dict[str, Any],
    output_dir: Path,
    aspect_ratio: str = "9:16",
    reference_image_url: Optional[str] = None,
) -> Path:
    """Call Luma Labs API and download the resulting clip."""
    if not LUMA_KEY:
        raise EnvironmentError("LUMA_API_KEY is not set. Add it to your .env file.")

    headers = {
        "Authorization": f"Bearer {LUMA_KEY}",
        "Content-Type": "application/json",
    }

    # Map aspect ratio
    ratio_map = {"9:16": "9:16", "16:9": "16:9", "1:1": "1:1"}
    luma_ratio = ratio_map.get(aspect_ratio, "9:16")

    duration = min(int(scene.get("duration", 5)), model_cfg["max_duration"])

    payload: Dict[str, Any] = {
        "model":        model_cfg["luma_model"],
        "prompt":       scene["visual_prompt"],
        "aspect_ratio": luma_ratio,
        "duration":     f"{duration}s",
    }
    if reference_image_url and model_cfg.get("supports_i2v"):
        payload["keyframes"] = {
            "frame0": {"type": "image", "url": reference_image_url}
        }

    # Submit
    resp = requests.post(
        "https://api.lumalabs.ai/dream-machine/v1/generations",
        json=payload,
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    gen_id = resp.json()["id"]

    # Poll until complete
    for _ in range(120):
        time.sleep(5)
        poll = requests.get(
            f"https://api.lumalabs.ai/dream-machine/v1/generations/{gen_id}",
            headers=headers,
            timeout=15,
        )
        poll.raise_for_status()
        data = poll.json()
        state = data.get("state")
        if state == "completed":
            video_url = data["assets"]["video"]
            clip_path = output_dir / f"scene_{scene['index']:02d}.mp4"
            _download(video_url, clip_path)
            return clip_path
        if state == "failed":
            raise RuntimeError(f"Luma generation {gen_id} failed: {data.get('failure_reason','unknown')}")

    raise TimeoutError(f"Luma generation {gen_id} did not complete within 10 minutes")


# ---------------------------------------------------------------------------
# Shared download helper
# ---------------------------------------------------------------------------

def _download(url: str, dest: Path) -> None:
    """Stream a URL to a local file."""
    r = requests.get(url, stream=True, timeout=120)
    r.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in r.iter_content(chunk_size=65536):
            f.write(chunk)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_clip(
    scene: Dict[str, Any],
    output_dir: Path,
    model: str = DEFAULT_MODEL,
    aspect_ratio: str = "9:16",
    reference_image_url: Optional[str] = None,
) -> Path:
    """
    Generate one clip from a scene dict.

    Args:
        scene:               Scene dict with index, visual_prompt, duration, etc.
        output_dir:          Directory to save the clip.
        model:               Model key from MODEL_REGISTRY (e.g. "minimax-h3").
        aspect_ratio:        "9:16" (default), "16:9", or "1:1".
        reference_image_url: Optional image URL for image-to-video models.

    Returns:
        Path to the downloaded .mp4 file.
    """
    if model not in MODEL_REGISTRY:
        raise ValueError(
            f"Unknown model '{model}'. Available: {', '.join(MODEL_REGISTRY.keys())}"
        )

    model_cfg = MODEL_REGISTRY[model]
    api = model_cfg["api"]

    print(f"  Scene {scene['index']} → {model_cfg['name']} ({api.upper()})")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if api == "fal":
        return _generate_fal(scene, model_cfg, output_dir, aspect_ratio, reference_image_url)
    elif api == "runway":
        return _generate_runway(scene, model_cfg, output_dir, aspect_ratio, reference_image_url)
    elif api == "luma":
        return _generate_luma(scene, model_cfg, output_dir, aspect_ratio, reference_image_url)
    else:
        raise ValueError(f"Unknown API backend '{api}' for model '{model}'")


def generate_all_clips(
    scenes: list,
    output_dir: Path,
    model: str = DEFAULT_MODEL,
    aspect_ratio: str = "9:16",
    reference_image_url: Optional[str] = None,
) -> list:
    """
    Generate all clips for a video.
    Returns a list of Paths in scene order.
    """
    clips = []
    for scene in scenes:
        clip = generate_clip(
            scene,
            output_dir,
            model=model,
            aspect_ratio=aspect_ratio,
            reference_image_url=reference_image_url,
        )
        clips.append(clip)
    return clips


def list_models(tier: Optional[str] = None) -> Dict[str, Dict]:
    """Return the model registry, optionally filtered by tier."""
    if tier:
        return {k: v for k, v in MODEL_REGISTRY.items() if v["tier"] == tier}
    return MODEL_REGISTRY


def estimate_cost(model: str, num_clips: int = 4, seconds_per_clip: int = 5) -> float:
    """Estimate total cost in USD for a video at the given model and clip settings."""
    if model not in MODEL_REGISTRY:
        raise ValueError(f"Unknown model '{model}'")
    price = MODEL_REGISTRY[model]["price_per_sec"]
    return round(price * seconds_per_clip * num_clips, 2)
