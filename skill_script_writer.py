"""
cinematic/skill_script_writer.py
Reads a skill sheet text file → generates a cinematic scene script via Groq.
The skill sheet defines everything: visual world, locations, camera grammar,
what to show, what never to appear.
"""

from __future__ import annotations
import json
import os
import re
from pathlib import Path
from typing import List, Dict, Any

from groq import Groq

GROQ_KEY   = os.getenv("GROQ_KEY", "")
GROQ_MODEL = "qwen/qwen3-32b"

SYSTEM_PROMPT = """You are a cinematic short-film director writing scene briefs for an AI video generator.

Your ONLY source of truth is the skill sheet provided. You must read it completely and generate scenes that are entirely faithful to:
- The visual world it describes
- The locations it specifies
- The camera grammar it defines
- The spaces and details it lists
- What it says must NEVER appear

Rules:
- Output ONLY valid JSON — no markdown fences, no commentary, no <think> blocks
- The JSON must be a list of scene objects
- Each scene object has EXACTLY these keys:
    "index"         : integer starting at 0
    "visual_prompt" : string — rich, specific, cinematic description. Must include:
                      1. Specific location from skill sheet
                      2. Specific space (entrance hall, pool, master suite etc.)
                      3. Light quality (golden hour, blue hour, etc.)
                      4. Camera move (from skill sheet camera grammar ONLY)
                      5. Material or detail that grounds the scene
                      6. Atmosphere (serene, extraordinary, silent, etc.)
                      Max 100 words. Specific always beats general.
    "duration"      : integer 6, 7, 8, or 9
    "camera_move"   : must be one of the moves listed in the skill sheet camera grammar
    "mood"          : one of: "dramatic", "serene", "mysterious", "triumphant", "melancholic"
    "audio_note"    : ambient sound that fits the space — subtle, natural, architectural
                      e.g. "distant ocean below, light wind through open terrace, silence"
    "narration"     : empty string "" — no voiceover for this skill sheet

Follow the scene structure from the skill sheet exactly:
  Scene 0 — THE ARRIVAL (exterior or entrance hall)
  Scene 1 — THE SPACE (defining interior room)
  Scene 2 — THE DETAIL (extreme close-up of material or craftsmanship)
  Scene 3 — THE WATER (pool, sea, bath, water feature)
  Scene 4 — THE HORIZON (the view the property was built to face)

What NEVER appears in any prompt: people, estate agents, price, for sale boards,
clutter, unmade beds, personal belongings, harsh lighting, text overlays, drone shots.
"""


def write_skill_script(
    skill_sheet_path: Path,
    location: str = "",
    num_scenes: int = 5,
) -> List[Dict[str, Any]]:
    """
    Read a skill sheet and generate a cinematic video script from it.

    Args:
        skill_sheet_path : path to the skill sheet .txt file
        location         : optional location override (e.g. "Amalfi Coast villa")
                          if empty, Groq picks one from the skill sheet's location list
        num_scenes       : number of scenes (default 5)

    Returns:
        List of scene dicts compatible with the existing pipeline
    """
    skill_sheet = Path(skill_sheet_path).read_text(encoding="utf-8")

    location_instruction = (
        f'Use this specific location: "{location}"'
        if location
        else "Choose one location from the LOCATIONS section of the skill sheet. Pick a specific, vivid one."
    )

    user_msg = (
        "Read this skill sheet completely, then generate a {}-scene cinematic video script "
        "that is entirely faithful to everything it defines.\n\n"
        "{}\n\n"
        "Return ONLY the JSON array. No thinking, no explanation, no markdown.\n\n"
        "SKILL SHEET:\n{}"
    ).format(num_scenes, location_instruction, skill_sheet)

    client = Groq(api_key=GROQ_KEY)
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0.75,
        max_tokens=1800,
    )

    raw = response.choices[0].message.content.strip()

    # Strip reasoning tokens
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    raw = raw.strip()

    scenes: List[Dict[str, Any]] = json.loads(raw)
    scenes = [s for s in scenes if isinstance(s, dict)]

    for s in scenes:
        s["duration"]  = max(6, min(9, int(s.get("duration", 7))))
        s.setdefault("camera_move", "slow push-in")
        s.setdefault("mood",        "serene")
        s.setdefault("audio_note",  "")
        s.setdefault("narration",   "")

    return scenes


if __name__ == "__main__":
    import sys
    sheet = sys.argv[1] if len(sys.argv) > 1 else "luxury_mansion_skill_sheet.txt"
    location = sys.argv[2] if len(sys.argv) > 2 else ""
    scenes = write_skill_script(Path(sheet), location=location)
    print(json.dumps(scenes, indent=2))
