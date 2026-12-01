"""
cinematic/clip_generator.py
Scene dict -> downloaded .mp4 clip via Kling on FAL AI (direct REST API).
"""
from __future__ import annotations
import os, time, httpx
from pathlib import Path
from typing import Dict, Any, Optional

FAL_KEY           = os.getenv("FAL_KEY", "")
KLING_MODEL_PRO   = "fal-ai/kling-video/v1-5/pro/text-to-video"
KLING_MODEL_STD   = "fal-ai/kling-video/v1-5/standard/text-to-video"
ASPECT_RATIO_9_16 = "9:16"
ASPECT_RATIO_16_9 = "16:9"
FAL_QUEUE_BASE    = "https://queue.fal.run"


def _auth():
    return {"Authorization": f"Key {FAL_KEY}"}


def _post_headers():
    return {"Authorization": f"Key {FAL_KEY}", "Content-Type": "application/json"}


def _build_kling_prompt(scene: Dict[str, Any]) -> str:
    base   = scene["visual_prompt"].strip().rstrip(".")
    camera = scene.get("camera_move", "static")
    mood   = scene.get("mood", "cinematic")
    parts  = []
    if camera != "static":
        parts.append(f"{camera} camera movement")
    parts += [f"{mood} mood", "cinematic color grading, high detail, 4K quality"]
    return base + ". " + ", ".join(parts) + "."


def generate_clip(
    scene: Dict[str, Any],
    output_dir: Path,
    aspect_ratio: str = ASPECT_RATIO_9_16,
    use_pro: bool = True,
    reference_image_url: Optional[str] = None,
) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    model  = KLING_MODEL_PRO if use_pro else KLING_MODEL_STD
    prompt = _build_kling_prompt(scene)
    idx    = scene.get("index", 0)

    payload: Dict[str, Any] = {
        "prompt":          prompt,
        "duration":        "5",
        "aspect_ratio":    aspect_ratio,
        "negative_prompt": (
            "blurry, low quality, watermark, text, subtitle, caption, "
            "talking head, static image, still photo, bad anatomy, deformed"
        ),
        "cfg_scale": 0.5,
    }
    if reference_image_url:
        payload["image_url"] = reference_image_url

    print(f"[clip_generator] Scene {idx}: submitting to {model}")
    print(f"[clip_generator] Prompt: {prompt[:100]}...")

    # Submit job
    with httpx.Client(timeout=30) as client:
        resp = client.post(
            f"{FAL_QUEUE_BASE}/{model}",
            headers=_post_headers(),
            json={"input": payload},
        )
        resp.raise_for_status()
        data       = resp.json()
        request_id = data["request_id"]

    status_url = f"{FAL_QUEUE_BASE}/{model}/requests/{request_id}/status"
    result_url = f"{FAL_QUEUE_BASE}/{model}/requests/{request_id}"
    print(f"[clip_generator] Scene {idx}: queued request_id={request_id}")

    # Poll status (GET only, no Content-Type header)
    for attempt in range(120):
        time.sleep(5)
        with httpx.Client(timeout=30) as client:
            sr = client.get(status_url, headers=_auth())
            sr.raise_for_status()
            status = sr.json().get("status", "IN_QUEUE")
        print(f"[clip_generator] Scene {idx}: status={status} ({attempt * 5}s)")
        if status == "COMPLETED":
            break
        if status in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"FAL job {request_id} failed: {status}")

    # Fetch result
    with httpx.Client(timeout=30) as client:
        rr = client.get(result_url, headers=_auth())
        rr.raise_for_status()
        result = rr.json()

    video_url = (result.get("video") or {}).get("url") or result.get("url")
    if not video_url:
        raise RuntimeError(f"No video URL in result for scene {idx}: {result}")

    clip_path = output_dir / f"clip_{idx:02d}.mp4"
    _download(video_url, clip_path)
    print(f"[clip_generator] Scene {idx}: saved -> {clip_path}")
    return clip_path


def _download(url: str, dest: Path, retries: int = 3) -> None:
    for attempt in range(retries):
        try:
            with httpx.Client(timeout=120, follow_redirects=True) as client:
                r = client.get(url)
                r.raise_for_status()
                dest.write_bytes(r.content)
            return
        except Exception as e:
            if attempt == retries - 1:
                raise
            time.sleep(5)


def generate_all_clips(
    scenes,
    output_dir,
    aspect_ratio=ASPECT_RATIO_9_16,
    use_pro=True,
    reference_image_url=None,
):
    clips = []
    for scene in sorted(scenes, key=lambda s: s.get("index", 0)):
        clips.append(generate_clip(
            scene, output_dir,
            aspect_ratio=aspect_ratio,
            use_pro=use_pro,
            reference_image_url=reference_image_url,
        ))
    return clips
