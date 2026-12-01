"""
cinematic/assembler.py
"""
from __future__ import annotations
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Dict, Any

FADE_DURATION   = 0.4
MUSIC_VOLUME    = 0.12
AMBIENT_VOLUME  = 0.18
CAPTION_SIZE    = 52
CAPTION_COLOR   = "white"
CAPTION_SHADOW  = "0x40000000"
CAPTION_Y       = "h-180"
RESOLUTION_9_16 = (1080, 1920)
RESOLUTION_16_9 = (1920, 1080)


def _run(cmd, label=""):
    print("[assembler] {}: {}...".format(label, ' '.join(cmd[:6])))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("FFmpeg error ({}):\n{}".format(label, r.stderr[-2000:]))


def _probe_duration(path: Path) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True,
    )
    return float(p.stdout.strip() or "5")


def _scale_filter(w, h):
    return (
        "scale={}:{}:force_original_aspect_ratio=decrease,"
        "pad={}:{}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
    ).format(w, h, w, h)


def _normalize_clips(clips, work_dir, width, height):
    normalized = []
    for i, clip in enumerate(clips):
        out = work_dir / "norm_{:02d}.mp4".format(i)
        _run([
            "ffmpeg", "-y", "-i", str(clip),
            "-vf", _scale_filter(width, height),
            "-r", "24",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-an",
            str(out),
        ], "normalize {}".format(i))
        normalized.append(out)
    return normalized


def _concat_with_xfade(clips, work_dir, fade):
    if len(clips) == 1:
        out = work_dir / "joined.mp4"
        _run([
            "ffmpeg", "-y",
            "-i", str(clips[0]),
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2",
            "-shortest", str(out),
        ], "single+audio")
        return out

    durations = [_probe_duration(c) for c in clips]
    inputs = []
    for clip in clips:
        inputs += ["-i", str(clip)]

    parts = []
    offset = 0.0
    cur = "[0:v]"
    for i in range(1, len(clips)):
        offset += durations[i - 1] - fade
        nxt = "[{}:v]".format(i)
        out_lbl = "[xv{}]".format(i)
        parts.append(
            "{}{}xfade=transition=fade:duration={}:offset={:.3f}{}".format(
                cur, nxt, fade, offset, out_lbl)
        )
        cur = out_lbl

    jv = work_dir / "joined_vid.mp4"
    jo = work_dir / "joined.mp4"
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(parts),
        "-map", cur,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-an", str(jv),
    ], "xfade video-only")
    _run([
        "ffmpeg", "-y", "-i", str(jv),
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2",
        "-shortest", str(jo),
    ], "add silent audio")
    return jo


def _build_ambient_track(ambient_paths, clip_durations, work_dir):
    if not any(p for p in ambient_paths):
        return None

    parts = []
    for i, (apath, dur) in enumerate(zip(ambient_paths, clip_durations)):
        seg = work_dir / "amb_seg_{:02d}.mp3".format(i)
        if apath and apath.exists():
            _run([
                "ffmpeg", "-y", "-i", str(apath),
                "-t", "{:.3f}".format(dur),
                "-ar", "44100", "-ac", "2", str(seg),
            ], "trim ambient {}".format(i))
        else:
            _run([
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-t", "{:.3f}".format(dur),
                "-ar", "44100", "-ac", "2", str(seg),
            ], "silence ambient {}".format(i))
        parts.append(seg)

    list_file = work_dir / "ambient_list.txt"
    list_file.write_text("\n".join("file '{}'".format(str(p)) for p in parts))
    out = work_dir / "ambient_full.mp3"
    _run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-ar", "44100", "-ac", "2", str(out),
    ], "concat ambient")
    return out


def _mix_audio_layers(video_path, work_dir, ambient_path=None,
                      voiceover_path=None, music_path=None,
                      music_volume=MUSIC_VOLUME, ambient_volume=AMBIENT_VOLUME):
    out = work_dir / "with_audio.mp4"
    inputs = ["-i", str(video_path)]
    filter_parts = []
    mix_inputs = []
    input_idx = 1

    if ambient_path and ambient_path.exists():
        inputs += ["-i", str(ambient_path)]
        filter_parts.append("[{}:a]volume={},apad[amb]".format(input_idx, ambient_volume))
        mix_inputs.append("[amb]")
        input_idx += 1

    if voiceover_path and voiceover_path.exists():
        inputs += ["-i", str(voiceover_path)]
        filter_parts.append("[{}:a]volume=1.0,apad[vo]".format(input_idx))
        mix_inputs.append("[vo]")
        input_idx += 1

    if music_path and music_path.exists():
        inputs += ["-i", str(music_path)]
        filter_parts.append(
            "[{}:a]volume={},afade=t=in:st=0:d=2[mus]".format(input_idx, music_volume))
        mix_inputs.append("[mus]")
        input_idx += 1

    if not mix_inputs:
        return video_path

    filter_parts.append(
        "{}amix=inputs={}:duration=first:dropout_transition=2[aout]".format(
            "".join(mix_inputs), len(mix_inputs))
    )

    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
        "-shortest", str(out),
    ], "mix audio layers")
    return out


def _burn_captions(video_path, scenes, work_dir):
    out = work_dir / "captioned.mp4"
    parts = []
    t = 0.0
    for scene in sorted(scenes, key=lambda s: s.get("index", 0)):
        cap = (scene.get("audio_note", "") or "").strip()
        if not cap:
            t += scene.get("duration", 5)
            continue
        cap = cap.replace("'", "\\'").replace(":", "\\:")
        dur = scene.get("duration", 5)
        parts.append(
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            ":text='{}':fontcolor={}:fontsize={}".format(cap, CAPTION_COLOR, CAPTION_SIZE) +
            ":box=1:boxcolor={}:boxborderw=10".format(CAPTION_SHADOW) +
            ":x=(w-text_w)/2:y={}".format(CAPTION_Y) +
            ":enable='between(t,{:.2f},{:.2f})'".format(t, t + dur)
        )
        t += dur
    if not parts:
        return video_path
    _run([
        "ffmpeg", "-y", "-i", str(video_path),
        "-vf", ",".join(parts),
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "copy", str(out),
    ], "burn captions")
    return out


def assemble(
    clips, scenes, output_path,
    aspect_ratio="9:16", music_path=None, burn_captions=False,
    music_volume=MUSIC_VOLUME, fade_duration=FADE_DURATION,
    ambient_paths=None, voiceover_path=None, ambient_volume=AMBIENT_VOLUME,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = RESOLUTION_9_16 if aspect_ratio == "9:16" else RESOLUTION_16_9

    with tempfile.TemporaryDirectory() as _tmp:
        work = Path(_tmp)

        print("[assembler] Normalizing clips...")
        normalized = _normalize_clips(clips, work, w, h)

        print("[assembler] Joining clips with cross-fade...")
        joined = _concat_with_xfade(normalized, work, fade_duration)

        ambient_full = None
        if ambient_paths and any(p for p in ambient_paths):
            print("[assembler] Building ambient audio track...")
            clip_durations = [_probe_duration(c) for c in normalized]
            ambient_full = _build_ambient_track(ambient_paths, clip_durations, work)

        if ambient_full or voiceover_path or music_path:
            print("[assembler] Mixing audio layers...")
            joined = _mix_audio_layers(
                joined, work,
                ambient_path=ambient_full,
                voiceover_path=voiceover_path,
                music_path=Path(music_path) if music_path else None,
                music_volume=music_volume,
                ambient_volume=ambient_volume,
            )

        if burn_captions and scenes:
            print("[assembler] Burning captions...")
            joined = _burn_captions(joined, scenes, work)

        _run([
            "ffmpeg", "-y", "-i", str(joined),
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
            "-pix_fmt", "yuv420p",
            "-b:v", "4M", "-maxrate", "4M", "-bufsize", "8M",
            "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_path),
        ], "final encode")

    print("[assembler] Done -> {}".format(output_path))
    return output_path
