from __future__ import annotations
# Auto-load .env
import pathlib as _pl, os as _os
_env = _pl.Path(__file__).parent / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        if _line.strip() and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            _os.environ.setdefault(_k.strip(), _v.strip().strip(chr(39)).strip(chr(34)))

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

import fal_client as fal

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from cinematic.script_writer   import write_script
from cinematic.clip_generator  import generate_all_clips
from cinematic.assembler       import assemble
from cinematic.publisher       import publish_all
from cinematic.audio_generator import generate_all_audio

OUTPUT_DIR       = Path(os.getenv("OUTPUT_DIR", r"C:\app\outputs"))
TEMP_DIR         = Path(os.getenv("TEMP_DIR",   r"C:\tmp\cinematic"))
DEFAULT_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")


def upload_to_fal(path: Path) -> str:
    with open(path, "rb") as f:
        url = fal.upload(f.read(), content_type="video/mp4")
    return url


def run_pipeline(
    prompt, style="cinematic", aspect_ratio="9:16", num_scenes=5,
    music_path="", burn_captions=False, use_pro=True,
    reference_image_url="", publish_to=None, caption="", job_id="",
    with_voiceover=False, with_ambient=False, voice_id="", progress_cb=None,
) -> dict:
    if publish_to is None:
        publish_to = []

    job_id    = job_id or str(uuid.uuid4())[:8]
    clips_dir = TEMP_DIR / job_id / "clips"
    audio_dir = TEMP_DIR / job_id / "audio"
    clips_dir.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "cinematic_{}.mp4".format(job_id)

    def _progress(stage, pct):
        print("[pipeline:{}] {} ({}%)".format(job_id, stage, pct))
        if progress_cb:
            progress_cb(stage, pct)

    _progress("writing_script", 5)
    if hand_script:
        scenes = hand_script
        print("[pipeline:{}] Using hand-crafted script: {} scenes".format(job_id, len(scenes)))
    else:
        scenes = write_script(prompt, style=style, num_scenes=num_scenes)
    print("[pipeline:{}] Script: {} scenes".format(job_id, len(scenes)))

    _progress("generating_clips", 15)
    clips = generate_all_clips(
        scenes, output_dir=clips_dir, aspect_ratio=aspect_ratio,
        use_pro=use_pro, reference_image_url=reference_image_url or None,
    )

    ambient_paths  = None
    voiceover_path = None
    if with_ambient or with_voiceover:
        _progress("generating_audio", 65)
        audio_result = generate_all_audio(
            scenes, output_dir=audio_dir,
            voice_id=voice_id or DEFAULT_VOICE_ID,
            skip_ambient=not with_ambient,
            skip_voiceover=not with_voiceover,
        )
        ambient_paths  = audio_result["ambient"]  if with_ambient   else None
        voiceover_path = audio_result["voiceover"] if with_voiceover else None

    _progress("assembling", 75)
    music = Path(music_path) if music_path and Path(music_path).exists() else None
    final_path = assemble(
        clips=clips, scenes=scenes, output_path=output_path,
        aspect_ratio=aspect_ratio, music_path=music,
        burn_captions=burn_captions,
        ambient_paths=ambient_paths, voiceover_path=voiceover_path,
    )

    _progress("uploading", 88)
    public_url = upload_to_fal(final_path)
    print("[pipeline:{}] Public URL: {}".format(job_id, public_url))

    publish_results = {}
    if publish_to:
        _progress("publishing", 93)
        cap = caption or "{} #cinematic #mediahouz".format(prompt)
        publish_results = publish_all(
            video_path=final_path, caption=cap, title=prompt[:100],
            video_public_url=public_url, platforms=publish_to,
        )

    _progress("done", 100)
    return {
        "job_id": job_id, "output": str(final_path),
        "output_url": public_url, "scenes": scenes,
        "clips": [str(c) for c in clips], "published": publish_results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mediahouz Cinematic Pipeline")
    parser.add_argument("--prompt",    required=True)
    parser.add_argument("--style",     default="cinematic")
    parser.add_argument("--aspect",    default="9:16", choices=["9:16", "16:9"])
    parser.add_argument("--scenes",    type=int, default=5)
    parser.add_argument("--music",     default="")
    parser.add_argument("--captions",  action="store_true")
    parser.add_argument("--standard",  action="store_true")
    parser.add_argument("--ref",       default="")
    parser.add_argument("--publish",   nargs="*", default=[], choices=["instagram", "tiktok"])
    parser.add_argument("--caption",   default="")
    parser.add_argument("--voiceover", action="store_true")
    parser.add_argument("--ambient",   action="store_true")
    parser.add_argument("--voice-id",  default="")
    parser.add_argument("--script",    default="", help="Path to hand-crafted JSON script file")
    args = parser.parse_args()

    # Load hand-crafted script if provided
    hand_script = None
    if args.script and Path(args.script).exists():
        import json as _json
        hand_script = _json.loads(Path(args.script).read_text())
        print(f"[pipeline] Using hand-crafted script: {len(hand_script)} scenes")

    result = run_pipeline(
        prompt=args.prompt, style=args.style, aspect_ratio=args.aspect,
        num_scenes=args.scenes, music_path=args.music,
        burn_captions=args.captions, use_pro=not args.standard,
        reference_image_url=args.ref, publish_to=args.publish,
        caption=args.caption, with_voiceover=args.voiceover,
        with_ambient=args.ambient, voice_id=args.voice_id,
    )

    print("\n-- Result " + "-" * 54)
    print(json.dumps(result, indent=2, default=str))


