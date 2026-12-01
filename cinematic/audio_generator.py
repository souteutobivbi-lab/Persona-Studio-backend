"""
cinematic/audio_generator.py
Generates per-scene ambient audio and a full voiceover track via ElevenLabs.

Requires:
  - ELEVENLABS_KEY env var
  - pip install elevenlabs httpx
"""

from __future__ import annotations
import os
import httpx
from pathlib import Path
from typing import List, Dict, Any, Optional

ELEVENLABS_KEY = os.getenv("ELEVENLABS_KEY", "")

_SFX_URL   = "https://api.elevenlabs.io/v1/sound-generation"
_TTS_URL   = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"

AMBIENT_VOLUME  = 0.18
AMBIENT_SOLO    = 0.35


def _headers() -> dict:
    return {"xi-api-key": ELEVENLABS_KEY, "Content-Type": "application/json"}


def generate_scene_ambient(scene: Dict[str, Any], output_path: Path) -> Optional[Path]:
    audio_note = (scene.get("audio_note") or "").strip()
    if not audio_note:
        return None

    duration = float(scene.get("duration", 5))

    try:
        resp = httpx.post(
            _SFX_URL,
            headers=_headers(),
            json={
                "text": audio_note,
                "duration_seconds": min(duration, 22.0),
                "prompt_influence": 0.35,
            },
            timeout=60,
        )
        resp.raise_for_status()
    except Exception as e:
        print("[audio] WARNING: ambient generation failed for scene {}: {}".format(
            scene.get("index", "?"), e))
        return None

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(resp.content)
    print("[audio] Ambient scene {}: {}".format(scene.get("index", "?"), output_path.name))
    return output_path


def generate_voiceover(
    scenes: List[Dict[str, Any]],
    output_path: Path,
    voice_id: str = DEFAULT_VOICE_ID,
) -> Optional[Path]:
    lines = []
    for s in sorted(scenes, key=lambda x: x.get("index", 0)):
        line = (s.get("narration") or "").strip()
        if line:
            lines.append(line)

    if not lines:
        print("[audio] No narration lines found — skipping voiceover.")
        return None

    full_text = "  ".join(lines)

    url = _TTS_URL.format(voice_id=voice_id)
    try:
        resp = httpx.post(
            url,
            headers=_headers(),
            json={
                "text": full_text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {
                    "stability": 0.55,
                    "similarity_boost": 0.80,
                    "style": 0.20,
                    "use_speaker_boost": True,
                },
            },
            timeout=120,
        )
        resp.raise_for_status()
    except Exception as e:
        print("[audio] WARNING: voiceover generation failed: {}".format(e))
        return None

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(resp.content)
    print("[audio] Voiceover -> {}".format(output_path.name))
    return output_path


def generate_all_audio(
    scenes: List[Dict[str, Any]],
    output_dir: Path,
    voice_id: str = DEFAULT_VOICE_ID,
    skip_ambient: bool = False,
    skip_voiceover: bool = False,
) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    result: Dict[str, Any] = {"ambient": [], "voiceover": None}

    if not skip_ambient:
        print("[audio] Generating ambient audio for {} scenes...".format(len(scenes)))
        for scene in sorted(scenes, key=lambda s: s.get("index", 0)):
            idx = scene.get("index", len(result["ambient"]))
            out = output_dir / "ambient_{:02d}.mp3".format(idx)
            path = generate_scene_ambient(scene, out)
            result["ambient"].append(path)
    else:
        result["ambient"] = [None] * len(scenes)

    if not skip_voiceover:
        print("[audio] Generating voiceover...")
        vo_path = output_dir / "voiceover.mp3"
        result["voiceover"] = generate_voiceover(scenes, vo_path, voice_id=voice_id)

    return result