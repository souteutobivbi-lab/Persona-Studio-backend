"""
cinematic/skill_script_writer.py
Reads a skill sheet text file -> generates a full cinematic scene script via Groq.
All scenes are AI-generated from the skill sheet. No hardcoding.
"""

from __future__ import annotations
import json
import os
import re
from pathlib import Path
from typing import List, Dict, Any

from groq import Groq

GROQ_KEY   = os.getenv("GROQ_API_KEY", os.getenv("GROQ_KEY", ""))
GROQ_MODEL = "openai/gpt-oss-120b"

SYSTEM_PROMPT = """You are a world-class cinematic director writing scene prompts for an AI video generator.
You create short-form luxury property videos for TikTok, Instagram Reels, and YouTube Shorts.
Your prompts must generate visuals that make viewers stop scrolling and feel genuine desire.

OUTPUT FORMAT: Return ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.

Each scene object has EXACTLY these keys:
  "index"         : integer 0, 1, 2, 3
  "visual_prompt" : string, max 120 words
  "duration"      : 5 or 6
  "camera_move"   : one of: "slow push-in", "slow pull-back", "gentle pan", "tracking shot"
  "mood"          : one of: "dramatic", "serene", "mysterious", "triumphant"
  "audio_note"    : one line of ambient sound
  "narration"     : ""

HOW TO WRITE A VISUAL PROMPT THAT GENERATES SPECTACULAR INTERIORS:
Do NOT write furniture brand names - the video AI ignores them.
Instead describe what the camera actually SEES in physical, visual terms:

WRONG: "Minotti sofa in bouclé"
RIGHT: "an enormous curved low-profile sofa upholstered in thick cream bouclé fabric,
        four metres wide, sitting on a hand-knotted wool rug in ivory and sand tones"

WRONG: "luxurious bedroom"
RIGHT: "a vast master bedroom with a king-size platform bed in dark stained oak,
        dressed in layered ivory linen, four oversized pillows, a cashmere throw at the foot,
        flanked by slim brass reading lamps on floating walnut nightstands"

WRONG: "book-matched marble island"
RIGHT: "a twelve-foot kitchen island in white marble with dramatic grey veining running
        the full length, waterfall edges, integrated brass sink, six pendant lights hanging above"

ALWAYS describe:
- The SIZE and SCALE of furniture (enormous, four metres wide, floor-to-ceiling, twelve-foot)
- The MATERIAL in visual terms (thick cream bouclé, dark stained oak, white marble with grey veining)
- The COLOUR palette (ivory, sand, brass, dark walnut, warm grey, aged stone)
- The ARRANGEMENT (centred in the room, flanked by, running the full length)
- LIGHT hitting surfaces (golden light raking across the marble, warm glow reflecting in the glass)
- DEPTH and LAYERS (foreground sofa, mid-ground fireplace, background glass wall with view)

SCENE STRUCTURE - generate exactly N scenes (N is specified in the user message):

  Scene 0 - THE ARRIVAL (EXTERIOR ONLY - CAMERA IN MOTION):

    HOW TO WRITE SCENE 0 - WRONG vs RIGHT:

    WRONG: "Beverly Hills estate at golden hour, a sleek limestone facade with floor-to-ceiling glass..."
    WHY WRONG: This describes a static picture. The video AI will generate a still image, not movement.

    WRONG: "Exterior of the mansion with manicured hedges and a long driveway leading to the entrance."
    WHY WRONG: No camera motion. No sense of scale. No depth of field. No movement through space.

    RIGHT: "Camera glides slowly forward along a wide stone driveway, the enormous four-storey limestone
    and glass facade filling the frame ahead, manicured box hedges flanking both sides, the mansion
    growing larger with every frame, golden late-afternoon sun raking across the pale stone, long
    shadows stretching toward the camera, the front door fifty metres ahead, sky above a deep amber."

    RIGHT: "Camera tracks smoothly forward from the iron entrance gates, the sprawling white render
    and glass mansion ahead growing to fill the entire frame, twin rows of pencil cypresses lining
    the approach, terracotta gravel crunching beneath, the building revealing itself - wing by wing -
    as the camera advances, ochre sunlight flooding the facade, upper windows glowing gold."

    STRUCTURE YOUR SCENE 0 PROMPT LIKE THIS:
    1. BEGIN with the camera action: "Camera glides / tracks / moves slowly / drifts forward..."
    2. NAME what the camera is moving THROUGH (driveway, gates, garden path, motor court)
    3. DESCRIBE the mansion ahead - its scale, materials, number of storeys, wings visible
    4. ADD depth: what flanks the approach (hedges, trees, water features, parked cars)
    5. DESCRIBE the light on the facade and sky above
    6. END with the destination growing closer (front door, entrance portico, steps ahead)

    The visual_prompt for Scene 0 MUST begin with "Camera" followed by a movement verb.
    NEVER begin with the building name, the location, or a description of the facade.

  Scene 1 - THE SHOWPIECE INTERIOR:
    The single most spectacular interior space for this specific location and property type.
    Choose something unexpected - NOT always the living room.
    Options: wine cellar with atmospheric lighting, home cinema with deep seating,
    indoor pool under glass ceiling, chef kitchen with marble island, grand staircase atrium,
    home spa with stone plunge pool, library with floor-to-ceiling shelving.
    Describe the FULL ROOM - wide enough to show scale. Name every visible surface and object
    in physical visual terms. Golden or dramatic light. Camera moves slowly through the space.

  Scene 2 - THE LIVING HEART:
    A different room from Scene 1. The main living space or master suite.
    Must feel like the cover of Architectural Digest.
    Describe the enormous curved sofa, the coffee table, the fireplace, the artwork on the wall,
    the curtains, the floor, the ceiling height, the view through the glass.
    Every object described in physical terms - size, material, colour, texture.
    Camera pulls back slowly to reveal the full scale of the room.

  Scene 3 - THE OUTDOOR MONEY SHOT:
    The outdoor space that makes this property unforgettable.
    Must be DIFFERENT from any water shown in Scene 1.
    Options: infinity pool dissolving into the view, terrace with outdoor dining set for no one,
    walled garden with stone paths, rooftop deck with city lights below.
    Wide shot. Golden or blue hour. Still water or gentle movement. No people.
    Describe the stone, the water colour, the sky, the view beyond.

STRICT RULES:
- No two scenes can show the same TYPE of space
- Scene 0 is ALWAYS exterior - never interior
- Never say "luxurious", "stunning", "beautiful" - show it, don't label it
- No people, no estate agents, no prices, no text overlays, no drone shots
- Every interior scene must describe at least 5 specific visible objects with their materials and colours
"""


def write_skill_script(
    skill_sheet_path: Path,
    location: str = "",
    num_scenes: int = 4,
) -> List[Dict[str, Any]]:
    """
    Read a skill sheet and generate a full 4-scene cinematic video script.
    All scenes are AI-generated. No hardcoding. Every video is unique.
    """
    skill_sheet = Path(skill_sheet_path).read_text(encoding="utf-8")

    location_instruction = (
        'Use this specific location: "' + location + '". '
        'Pick the spaces that are most spectacular and visually varied for this property type.'
        if location
        else "Choose one location from the LOCATIONS section of the skill sheet. "
             "Pick a specific, vivid one with strong visual character."
    )

    indices = ", ".join(str(i) for i in range(num_scenes))
    user_msg = (
        f"Read this skill sheet completely. Generate exactly {num_scenes} scene objects with index {indices}.\n\n"
        + location_instruction + "\n\n"
        "CRITICAL: Each scene must show a completely different type of space. "
        "Describe every interior in physical visual terms - size, material, colour, texture, light. "
        "Make each prompt rich enough that an AI video model can render a spectacular room.\n\n"
        "SCENE 0 RULE: The visual_prompt for Scene 0 MUST begin with the word 'Camera' followed "
        "by a movement verb (glides, tracks, moves, drifts). It must describe the camera travelling "
        "TOWARD the mansion from the driveway or street. Never begin Scene 0 with the building name "
        "or a description of the facade. The camera is moving - write what it sees as it moves.\n\n"
        f"Return ONLY the JSON array of {num_scenes} objects. No thinking. No explanation. No markdown.\n\n"
        "SKILL SHEET:\n" + skill_sheet
    )

    client = Groq(api_key=GROQ_KEY)
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0.85,
        max_tokens=4000,
    )

    raw = response.choices[0].message.content.strip()

    # Strip reasoning tokens and markdown fences
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    raw = raw.strip()

    scenes: List[Dict[str, Any]] = json.loads(raw)
    scenes = [s for s in scenes if isinstance(s, dict)]

    # Scene 0: the model writes camera movement as the last clause in a long
    # comma-separated sentence. Split on commas, pull the motion clause(s) to
    # the front, then reassemble - the content is fully AI-generated, just reordered.
    if scenes and scenes[0].get("index", 0) == 0:
        s0 = scenes[0]
        prompt = s0.get("visual_prompt", "").rstrip(". ")
        # Split on commas, semicolons, and sentence boundaries - covers all model styles
        motion_pattern = re.compile(
            r'\b(camera|glides?|drifts?|push(?:es)?\s+in|pull(?:s)?\s+back|'
            r'dolly|crane|slowly\s+moves?|moves?\s+(forward|slowly|toward)|'
            r'tracks?\s+(forward|slowly|toward))\b',
            re.IGNORECASE
        )
        # Split on any of: period-space, semicolon-space, or comma-space
        raw_parts = re.split(r'[;,]\s+|(?<=[.!?])\s+', prompt)
        clauses = [c.strip().rstrip('.') for c in raw_parts if c.strip()]
        motion = [c for c in clauses if motion_pattern.search(c)]
        static = [c for c in clauses if c not in motion]
        if motion and static:
            s0["visual_prompt"] = ", ".join(motion + static) + "."

    for i, s in enumerate(scenes):
        s["index"]    = i
        s["duration"] = max(5, min(6, int(s.get("duration", 5))))
        s.setdefault("camera_move", "slow push-in")
        s.setdefault("mood",        "serene")
        s.setdefault("audio_note",  "silence")
        s.setdefault("narration",   "")

    return scenes


if __name__ == "__main__":
    import sys
    sheet    = sys.argv[1] if len(sys.argv) > 1 else "luxury_mansion_skill_sheet.txt"
    location = sys.argv[2] if len(sys.argv) > 2 else ""
    scenes   = write_skill_script(Path(sheet), location=location)
    print(json.dumps(scenes, indent=2))
