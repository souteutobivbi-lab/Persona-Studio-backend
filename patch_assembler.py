"""
Run this once from any directory:
  python patch_assembler.py

It rewrites _concat_with_xfade in assembler.py to handle video-only clips.
"""
import pathlib, sys

TARGET = pathlib.Path(r"C:\Users\agnie\Projects\persona-studio-backend\cinematic\assembler.py")

src = TARGET.read_text(encoding="utf-8").replace("\r\n", "\n")

# ── sanity check ────────────────────────────────────────────────────────────
if "acrossfade" not in src:
    sys.exit("ERROR: 'acrossfade' not found — wrong file or already patched?")

# ── new helpers + function ───────────────────────────────────────────────────
NEW_FUNC = '''
def _has_audio(clip) -> bool:
    """Return True if the clip file contains at least one audio stream."""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=codec_type",
         "-of", "default=noprint_wrappers=1:nokey=1", str(clip)],
        capture_output=True, text=True,
    )
    return bool(r.stdout.strip())


def _concat_with_xfade(
    clips: List[Path],
    work_dir: Path,
    fade: float,
    width: int,
    height: int,
) -> Path:
    """
    Join clips with xfade cross-dissolve.
    Handles video-only clips (no audio stream) by detecting audio first.
    """
    if len(clips) == 1:
        return clips[0]

    durations = []
    for clip in clips:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(clip)],
            capture_output=True, text=True,
        )
        durations.append(float(probe.stdout.strip() or "5"))

    clips_have_audio = _has_audio(clips[0])
    inputs = []
    for clip in clips:
        inputs += ["-i", str(clip)]

    filter_parts = []
    video_labels = [f"[{i}:v]" for i in range(len(clips))]
    audio_labels = [f"[{i}:a]" for i in range(len(clips))]
    offset = 0.0
    cur_v = video_labels[0]
    cur_a = audio_labels[0] if clips_have_audio else None

    for i in range(1, len(clips)):
        offset += durations[i - 1] - fade
        next_v = video_labels[i]
        out_v  = f"[xv{i}]"
        filter_parts.append(
            f"{cur_v}{next_v}xfade=transition=fade:duration={fade}:offset={offset:.3f}{out_v}"
        )
        cur_v = out_v
        if clips_have_audio:
            next_a = audio_labels[i]
            out_a  = f"[xa{i}]"
            filter_parts.append(f"{cur_a}{next_a}acrossfade=d={fade}{out_a}")
            cur_a = out_a

    final_filter = ";".join(filter_parts)
    joined_vid = work_dir / "joined_vid.mp4"
    out_path   = work_dir / "joined.mp4"

    if clips_have_audio:
        _run([
            "ffmpeg", "-y", *inputs,
            "-filter_complex", final_filter,
            "-map", cur_v, "-map", cur_a,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-ar", "44100",
            str(out_path),
        ], "xfade join")
        return out_path

    # Video-only path
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", final_filter,
        "-map", cur_v,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-an",
        str(joined_vid),
    ], "xfade join (video-only)")

    # Add silent AAC track so music-mix / final-encode work uniformly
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
'''

# ── find and replace the old function block ──────────────────────────────────
start_marker = "def _concat_with_xfade("
end_marker   = "\ndef _mix_music("

start = src.find(start_marker)
end   = src.find(end_marker)

if start == -1 or end == -1:
    sys.exit(f"ERROR: could not locate function boundaries (start={start}, end={end})")

patched = src[:start] + NEW_FUNC + "\n" + src[end+1:]

TARGET.write_text(patched, encoding="utf-8")
print(f"Patched OK — {TARGET}")
print("Test with:")
print(r"  python -c \"from pathlib import Path; from cinematic.assembler import assemble; clips=sorted(Path(r'C:\tmp\cinematic\2fef6a9a\clips').glob('clip_*.mp4')); assemble(clips=clips,scenes=[],output_path=Path(r'C:\tmp\cinematic\test_out.mp4'))\"")
