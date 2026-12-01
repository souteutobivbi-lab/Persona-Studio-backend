from __future__ import annotations
# Auto-load .env
import pathlib as _pl, os as _os
_env = _pl.Path(__file__).parent / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        if _line.strip() and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            _os.environ.setdefault(_k.strip(), _v.strip().strip(chr(39)).strip(chr(34)))

"""
run_skill_video.py â€” Mediahouz Skill Sheet Video Pipeline
==========================================================
Reads a skill sheet â†’ generates scene script â†’ renders cinematic video.

Usage:
    python run_skill_video.py --skill luxury_mansion_skill_sheet.txt
    python run_skill_video.py --skill luxury_mansion_skill_sheet.txt --location "Amalfi Coast villa"
    python run_skill_video.py --skill vivienne_skill_sheet.txt --voiceover
"""

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import fal_client as fal

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from cinematic.clip_generator      import generate_all_clips
from cinematic.assembler           import assemble
from cinematic.publisher           import publish_all
from cinematic.audio_generator     import generate_all_audio
from cinematic.skill_script_writer import write_skill_script

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", r"C:\Users\agnie\Downloads\mediahouz_videos"))
TEMP_DIR         = Path(os.getenv("TEMP_DIR",   r"C:\tmp\cinematic"))
DEFAULT_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")


def upload_to_fal(path: Path) -> str:
    return "file://" + str(path)


def run_skill_pipeline(
    skill_sheet_path: str,
    location: str        = "",
    aspect_ratio: str    = "9:16",
    num_scenes: int      = 5,
    music_path: str      = "",
    with_voiceover: bool = False,
    with_ambient: bool   = False,
    voice_id: str        = "",
    publish_to: list     = None,
    caption: str         = "",
    job_id: str          = "",
    progress_cb          = None,
) -> dict:
    if publish_to is None:
        publish_to = []

    job_id    = job_id or str(uuid.uuid4())[:8]
    clips_dir = TEMP_DIR / job_id / "clips"
    audio_dir = TEMP_DIR / job_id / "audio"
    clips_dir.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "skill_{}.mp4".format(job_id)

    def _progress(stage, pct):
        print("[skill_pipeline:{}] {} ({}%)".format(job_id, stage, pct))
        if progress_cb:
            progress_cb(stage, pct)

    # 1. Generate script from skill sheet
    _progress("reading_skill_sheet", 5)
    print("[skill_pipeline:{}] Reading skill sheet: {}".format(job_id, skill_sheet_path))
    scenes = write_skill_script(
        Path(skill_sheet_path),
        location=location,
        num_scenes=4,
    )
    print("[skill_pipeline:{}] Script: {} scenes".format(job_id, len(scenes)))
    for s in scenes:
        print("  Scene {}: {}...".format(s["index"], s["visual_prompt"][:80]))

    # 2. Generate video clips
    _progress("generating_clips", 15)
    clips = generate_all_clips(
        scenes,
        output_dir=clips_dir,
        aspect_ratio=aspect_ratio,
        use_pro=True,
    )

    # 3. Audio (optional)
    ambient_paths  = None
    voiceover_path = None
    if with_ambient or with_voiceover:
        _progress("generating_audio", 65)
        audio_result = generate_all_audio(
            scenes,
            output_dir=audio_dir,
            voice_id=voice_id or DEFAULT_VOICE_ID,
            skip_ambient=not with_ambient,
            skip_voiceover=not with_voiceover,
        )
        ambient_paths  = audio_result["ambient"]  if with_ambient   else None
        voiceover_path = audio_result["voiceover"] if with_voiceover else None

    # 4. Assemble
    _progress("assembling", 75)
    music = Path(music_path) if music_path and Path(music_path).exists() else None
    final_path = assemble(
        clips=clips,
        scenes=scenes,
        output_path=output_path,
        aspect_ratio=aspect_ratio,
        music_path=music,
    )

    # 5. Upload
    _progress("uploading", 90)
    public_url = upload_to_fal(final_path)
    print("[skill_pipeline:{}] Public URL: {}".format(job_id, public_url))

    # 6. Publish
    publish_results = {}
    if publish_to:
        _progress("publishing", 95)
        cap = caption or "Luxury living #mediahouz #luxury #interiordesign"
        publish_results = publish_all(
            video_path=final_path,
            caption=cap,
            title=location or "Luxury Mansion",
            video_public_url=public_url,
            platforms=publish_to,
        )

    _progress("done", 100)
    return {
        "job_id":     job_id,
        "output":     str(final_path),
        "output_url": public_url,
        "location":   location,
        "scenes":     scenes,
        "clips":      [str(c) for c in clips],
        "published":  publish_results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mediahouz Skill Sheet Video Pipeline")
    parser.add_argument("--skill",     required=True, help="Path to skill sheet .txt file")
    parser.add_argument("--location",  default="",    help="Location override (e.g. 'Amalfi Coast villa')")
    parser.add_argument("--scenes",    type=int, default=5)
    parser.add_argument("--aspect",    default="9:16", choices=["9:16", "16:9"])
    parser.add_argument("--music",     default="")
    parser.add_argument("--voiceover", action="store_true")
    parser.add_argument("--ambient",   action="store_true")
    parser.add_argument("--voice-id",  default="")
    parser.add_argument("--publish",   nargs="*", default=[], choices=["instagram", "tiktok"])
    parser.add_argument("--caption",   default="")
    args = parser.parse_args()

    result = run_skill_pipeline(
        skill_sheet_path = args.skill,
        location         = args.location,
        aspect_ratio     = args.aspect,
        num_scenes       = args.scenes,
        music_path       = args.music,
        with_voiceover   = args.voiceover,
        with_ambient     = args.ambient,
        voice_id         = getattr(args, "voice_id", ""),
        publish_to       = args.publish,
        caption          = args.caption,
    )

    print("\n-- Result " + "-" * 54)
    print(json.dumps(result, indent=2, default=str))



