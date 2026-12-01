"""
cinematic/script_writer.py
"""
from __future__ import annotations
import json
import os
import re
from typing import List, Dict, Any

from groq import Groq

GROQ_KEY   = os.getenv("GROQ_KEY", "")
GROQ_MODEL = "qwen/qwen3.8-27b"

SYSTEM_PROMPT = """You are a cinematic short-film director writing scene briefs for an AI video generator.

Rules:
- Output ONLY valid JSON - no markdown fences, no commentary, no <think> blocks.
- The JSON must be a list of scene objects.
- Each scene object has EXACTLY these keys:
    "index"         : integer starting at 0
    "visual_prompt" : string - rich, cinematic description of what the camera sees.
                      Include: subject, action, setting, lighting, time of day, camera angle.
                      Do NOT include dialogue or text overlays. Max 120 words.
    "duration"      : integer 5, 6, or 7
    "camera_move"   : one of: "static", "slow push-in", "slow pull-out", "pan left",
                               "pan right", "tilt up", "tilt down", "tracking shot",
                               "overhead drone", "handheld"
    "mood"          : one of: "dramatic", "uplifting", "tense", "serene", "mysterious",
                               "energetic", "melancholic", "triumphant"
    "audio_note"    : short string - ambient sound description for sound design
                      e.g. "rain on cobblestones, distant thunder, howling wind"
    "narration"     : one or two short sentences of voiceover narration spoken over this scene.
                      Cinematic, poetic, present tense. Max 25 words.
                      e.g. "She runs. Not from the city, but toward something she cannot yet name."

Total video should feel like a coherent short film: opening -> build -> climax -> resolution.
Aspect ratio will be 9:16 vertical for Instagram/TikTok.
"""


def write_script(prompt: str, style: str = "cinematic", num_scenes: int = 5) -> List[Dict[str, Any]]:
    client = Groq(api_key=GROQ_KEY)

    user_msg = (
        "Create a {}-scene cinematic short video script for the following concept:\n\n"
        "\"{}\"\n\n"
        "Style: {}\n"
        "Format: 9:16 vertical, Instagram Reels / TikTok. 15-30 seconds total.\n"
        "Return ONLY the JSON array of scenes. No thinking, no explanation, no markdown."
    ).format(num_scenes, prompt, style)

    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0.8,
        max_tokens=900,
    )

    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    raw = raw.strip()

    scenes: List[Dict[str, Any]] = json.loads(raw)
    scenes = [s for s in scenes if isinstance(s, dict)]

    for s in scenes:
        s["duration"]   = max(5, min(7, int(s.get("duration", 5))))
        s.setdefault("camera_move", "static")
        s.setdefault("mood",        "cinematic")
        s.setdefault("audio_note",  "")
        s.setdefault("narration",   "")

    return scenes


if __name__ == "__main__":
    import sys
    prompt = " ".join(sys.argv[1:]) or "A lone wolf crossing a frozen mountain pass at sunrise"
    scenes = write_script(prompt)
    print(json.dumps(scenes, indent=2))
