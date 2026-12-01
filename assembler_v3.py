"""
cinematic/assembler.py
List of clip .mp4 paths  ->  one assembled .mp4 with:
  - cross-fade transitions between clips
  - optional background music (ducked under clips)
  - optional burned-in captions (white text, bottom-center)
  - format: 9:16 (1080x1920) or 16:9 (1920x1080)

Requires: ffmpeg in PATH
"""

from __future__ import annotations
import os
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Dict, Any


# -- constants -----------------------------------------------------------------
FADE_DURATION   = 0.4          # seconds of cross-fade between clips
MUSIC_VOLUME    = 0.15         # music volume relative to natural clip audio
CAPTION_FONT    = "Arial"
CAPTION_SIZE    = 52
CAPTION_COLOR   = "white"
CAPTION_SHADOW  = "0x40000000"  # semi-transparent black
CAPTION_Y       = "h-180"       # 180px from bottom

RESOLUTION_9_16 = (1080, 1920)
RESOLUTION_16_9 = (1920, 1080)


# -- helpers -------------------------------------------------------------------

def _run(cmd: List[str], label: str = "") -> None:
    print(f"[assembler]{' ' + label + ':' if label else ''} {' '.join(cmd[:6])}...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg error ({label}):\n{result.stderr[-2000:]}"
        )


def _scale_filter(w: int, h: int) -> str:
    """Force clip to target resolution, letterbox/pillarbox if needed."""
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,"
        f"setsar=1"
    )


def _has_audio(clip: Path) -> bool:
    """Return True if the clip file contains at least one audio stream."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "a",
            "-show_entries", "stream=codec_type",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(clip),
        ],
        capture_output=True, text=True,
    )
    return bool(result.stdout.strip())


def _normalize_clips(
    clips: List[Path],
    work_dir: Path,
    width: int,
    height: int,
) -> List[Path]:
    """Re-encode all clips to same resolution / codec / fps."""
    normalized: List[Path] = []
    for i, clip in enumerate(clips):
        out = work_dir / f"norm_{i:02d}.mp4"
        _run([
            "ffmpeg", "-y", "-i", str(clip),
            "-vf", _scale_filter(width, height),
            "-r", "24",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-an",   # strip audio here; we re-add cleanly in xfade step
            str(out),
        ], f"normalize clip {i}")
        normalized.append(out)
    return normalized


def _concat_with_xfade(
    clips: List[Path],
    work_dir: Path,
    fade: float,
    width: int,
    height: int,
) -> Path:
    """
    Join clips with xfade cross-dissolve (video-only).
    After joining, adds a silent AAC track so downstream
    music-mix / final-encode steps always have an audio stream.
    """
    if len(clips) == 1:
        # Even single clip needs a silent audio track
        out_path = work_dir / "joined.mp4"
        _run([
            "ffmpeg", "-y",
            "-i", str(clips[0]),
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "44100", "-ac", "2",
            "-shortest",
            str(out_path),
        ], "single clip + silent audio")
        return out_path

    # Probe durations
    durations = []
    for clip in clips:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(clip)],
            capture_output=True, text=True,
        )
        durations.append(float(probe.stdout.strip() or "5"))

    inputs = []
    for clip in clips:
        inputs += ["-i", str(clip)]

    # Build video-only xfade filter chain
    filter_parts = []
    video_labels = [f"[{i}:v]" for i in range(len(clips))]
    offset = 0.0
    cur_v = video_labels[0]

    for i in range(1, len(clips)):
        offset += durations[i - 1] - fade
        next_v = video_labels[i]
        out_v  = f"[xv{i}]"
        filter_parts.append(
            f"{cur_v}{next_v}xfade=transition=fade:duration={fade}:offset={offset:.3f}{out_v}"
        )
        cur_v = out_v

    final_filter = ";".join(filter_parts)
    joined_vid = work_dir / "joined_vid.mp4"
    out_path   = work_dir / "joined.mp4"

    # Step 1: video-only xfade
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", final_filter,
        "-map", cur_v,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-an",
        str(joined_vid),
    ], "xfade join (video-only)")

    # Step 2: add silent AAC track
    _run([
        "ffmpeg", "-y",
        "-i", str(joined_vid),
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-c:v", "copy",
        "-c:a", "aac", "-ar", "44100", "-ac", "2",
        "-shortest",
        str(out_path),
    ], "add silent audio")

    return out_path


def _mix_music(
    video_path: Path,
    music_path: Path,
    work_dir: Path,
    music_volume: float,
) -> Path:
    """Replace silent track with background music."""
    out_path = work_dir / "with_music.mp4"
    _run([
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-i", str(music_path),
        "-filter_complex",
        f"[1:a]volume={music_volume},afade=t=in:st=0:d=1[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-ar", "44100",
        "-shortest",
        str(out_path),
    ], "music mix")
    return out_path


def _burn_captions(
    video_path: Path,
    scenes: List[Dict[str, Any]],
    work_dir: Path,
) -> Path:
    """Burn scene captions (audio_note) at bottom of frame."""
    out_path = work_dir / "captioned.mp4"
    dt_parts = []
    t = 0.0
    for scene in sorted(scenes, key=lambda s: s.get("index", 0)):
        caption = scene.get("audio_note", "") or ""
        if not caption:
            t += scene.get("duration", 5)
            continue
        caption = caption.replace("'", "\\'").replace(":", "\\:")
        dur = scene.get("duration", 5)
        dt_parts.append(
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            f":text='{caption}'"
            f":fontcolor={CAPTION_COLOR}"
            f":fontsize={CAPTION_SIZE}"
            f":box=1:boxcolor={CAPTION_SHADOW}:boxborderw=10"
            f":x=(w-text_w)/2:y={CAPTION_Y}"
            f":enable='between(t,{t:.2f},{t + dur:.2f})'"
        )
        t += dur

    if not dt_parts:
        return video_path

    vf = ",".join(dt_parts)
    _run([
        "ffmpeg", "-y", "-i", str(video_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "copy",
        str(out_path),
    ], "burn captions")
    return out_path


def assemble(
    clips: List[Path],
    scenes: List[Dict[str, Any]],
    output_path: Path,
    aspect_ratio: str = "9:16",
    music_path: Optional[Path] = None,
    burn_captions: bool = False,
    music_volume: float = MUSIC_VOLUME,
    fade_duration: float = FADE_DURATION,
) -> Path:
    """
    Full assembly pipeline.

    Args:
        clips         : ordered list of .mp4 clip paths
        scenes        : scene dicts (for caption timing)
        output_path   : final output .mp4
        aspect_ratio  : "9:16" or "16:9"
        music_path    : optional background music .mp3/.wav
        burn_captions : whether to burn audio_note captions
        music_volume  : relative music volume (0.0-1.0)
        fade_duration : cross-fade seconds between clips

    Returns:
        Path to final .mp4
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    w, h = RESOLUTION_9_16 if aspect_ratio == "9:16" else RESOLUTION_16_9

    with tempfile.TemporaryDirectory() as _tmp:
        work = Path(_tmp)

        print("[assembler] Normalizing clips...")
        normalized = _normalize_clips(clips, work, w, h)

        print("[assembler] Joining clips with cross-fade...")
        joined = _concat_with_xfade(normalized, work, fade_duration, w, h)

        if music_path and Path(music_path).exists():
            print("[assembler] Mixing background music...")
            joined = _mix_music(joined, Path(music_path), work, music_volume)

        if burn_captions and scenes:
            print("[assembler] Burning captions...")
            joined = _burn_captions(joined, scenes, work)

        # Final encode pass
        _run([
            "ffmpeg", "-y", "-i", str(joined),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_path),
        ], "final encode")

    print(f"[assembler] Done -> {output_path}")
    return output_path
