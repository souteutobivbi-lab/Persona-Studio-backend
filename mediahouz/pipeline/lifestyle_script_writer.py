"""
lifestyle_script_writer.py
Reads a lifestyle persona skill sheet → generates a 4-scene cinematic script
where the PERSONA physically moves through luxury environments.
Built for: private jets, yachts, F1 paddocks, estates, Michelin dining, etc.
"""

from __future__ import annotations
import json
import os
import re
from pathlib import Path
from typing import List, Dict, Any

from groq import Groq

GROQ_KEY    = os.getenv("GROQ_API_KEY", os.getenv("GROQ_KEY", ""))
# Fallback chain — tried in order until one succeeds
GROQ_MODELS = [
    "openai/gpt-oss-120b",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "llama-3.1-70b-versatile",
    "gemma2-9b-it",
]

SYSTEM_PROMPT = """You are a director writing a 20-second short film — not a mood board.
The 4 scenes are 4 ACTS of ONE story. When played in sequence they form a complete
narrative with a beginning, middle and end. The persona is the protagonist.

OUTPUT FORMAT: Return ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.

Each scene object has EXACTLY these keys:
  "index"           : integer starting from 0
  "visual_prompt"   : string, max 150 words — describes what the AI video model renders
  "voiceover_text"  : string, 20-35 words — the persona speaking THIS SCENE'S line of the story
  "duration"        : 5
  "camera_move"     : one of: "slow push-in", "slow pull-back", "tracking shot", "gentle pan", "over-shoulder"
  "mood"            : one of: "dramatic", "serene", "powerful", "intimate", "epic"
  "scene_location"  : one line naming the location (e.g. "Private jet, 41,000 feet")

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NARRATIVE STRUCTURE — ONE STORY IN 4 ACTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Before writing the scenes, decide ONE story this video tells. It must have:
  - A clear starting point (something happens or begins)
  - A journey or development (things unfold)
  - A peak or turning point (the reason this day was different)
  - A resolution (how it ended / what it meant)

The 4 voiceover lines, read in order, must tell that story as a complete arc.
If you read only the voiceovers one after another, they should read like a short
first-person story — not 4 unrelated observations.

EXAMPLE of a coherent story arc (F1 theme):
  Scene 0 voiceover: "The call came at 6am. I was wheels up by noon."
  Scene 1 voiceover: "They gave me the garage pass. I've never stood this close to a car doing 300."
  Scene 2 voiceover: "In the debrief room, the data tells a different story than the grandstand ever could."
  Scene 3 voiceover: "By evening I was watching the replay on the boat. Some days just don't fit in a caption."

EXAMPLE of a BAD disconnected script (REJECTED):
  Scene 0 voiceover: "The jet is the fastest way to think."
  Scene 1 voiceover: "Monaco always has this energy."
  Scene 2 voiceover: "The paddock is a different world."
  Scene 3 voiceover: "The yacht is where it all makes sense."
  → These 4 lines have no story. Each scene is standalone. NEVER do this.

The story should come DIRECTLY from the persona's skill sheet — their world,
their specific experiences, their voice. Use real details from the sheet.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
HOW TO WRITE A VISUAL PROMPT — FACE TOWARD CAMERA, BODY MOVING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The persona is LIP-SYNCED — their face must be visible and roughly toward the camera.
But they are also ACTIVE and MOVING — not a static portrait.

The ideal shot: person in motion, face toward lens — striding forward, turning to
speak, moving through an environment while addressing the viewer.

WRONG: "Man walks away from camera toward jet."
RIGHT: "Full body shot, a sharply dressed man in a dark bespoke suit strides
        TOWARD the camera across the tarmac, Gulfstream G700 behind him, face
        forward, natural pace, afternoon sun on his face, camera holds steady"

WRONG: "Man at yacht railing looks at the sea."
RIGHT: "Three-quarter shot, a well-dressed man at the superyacht stern TURNS
        toward camera with a relaxed expression, wind in his jacket, Mediterranean
        wake behind, natural speed, face toward lens, real and unhurried"

ALWAYS in every visual_prompt:
- Face TOWARD camera — lips must be visible for lip sync
- Person in motion — walking forward, turning, body moving
- Full body or 3/4 shot — not chest-up portrait
- "natural speed", "face toward camera", "addressing the viewer"
- Light description — the AI needs to render lips clearly

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VOICEOVER — THE PERSONA TELLS THEIR STORY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Each voiceover line is ONE PART of the story — it must connect to the previous
and lead into the next. First person, direct, conversational, never boastful.
Never states a price. Never uses "luxury", "amazing", "incredible", "stunning".
British cadence — measured, dry when appropriate, never trying too hard.
20-35 words per scene.
"""


def write_lifestyle_script(
    skill_sheet_path: Path,
    situation: str = "",
    num_scenes: int = 4,
) -> List[Dict[str, Any]]:
    """
    Read a lifestyle persona skill sheet and generate a 4-scene cinematic
    video script where the persona is physically present and active in every scene.
    """
    skill_sheet = Path(skill_sheet_path).read_text(encoding="utf-8")

    if situation:
        story_instruction = (
            f'The story is about: "{situation}". '
            f'Build all 4 scenes as a narrative arc around this specific moment or theme. '
            f'The 4 voiceovers must tell this story from start to finish.'
        )
    else:
        story_instruction = (
            "Choose ONE story this persona lived — a specific day, trip, or experience "
            "from their skill sheet. Build all 4 scenes as a 4-act narrative arc of that story. "
            "The 4 voiceovers must read as one continuous first-person account when played in sequence."
        )

    user_msg = (
        "Write a 4-scene short film script — ONE story, 4 acts.\n\n"
        "STEP 1: Decide the story. Write it as one sentence before the JSON:\n"
        "  'STORY: [one sentence describing the narrative arc]'\n\n"
        "STEP 2: Break the story into 4 scenes (index 0, 1, 2, 3), each at a different "
        "location, each advancing the narrative.\n\n"
        "⚠️  THE 4 VOICEOVERS MUST CONNECT:\n"
        "   Reading them in order must tell the full story.\n"
        "   Each line must reference or lead into the next.\n"
        "   FORBIDDEN: 4 standalone observations with no narrative link.\n\n"
        "⚠️  EVERY visual_prompt MUST start with the PERSON:\n"
        "   'A well-dressed man in a dark bespoke suit [action]...'\n"
        "   NEVER start with camera moves or environment descriptions.\n\n"
        + story_instruction + "\n\n"
        "RULES:\n"
        "1. 4 different locations from the skill sheet.\n"
        "2. Person physically present and facing camera in every scene.\n"
        "3. voiceover_text: 20-35 words, first-person, conversational, never boastful.\n"
        "4. The 4 voiceovers form ONE coherent story arc — not 4 separate thoughts.\n\n"
        "Return the STORY line, then ONLY the JSON array. No other text.\n\n"
        "SKILL SHEET:\n" + skill_sheet
    )

    client = Groq(api_key=GROQ_KEY)
    last_exc = None
    response  = None
    for model_name in GROQ_MODELS:
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": user_msg},
                ],
                temperature=0.85,
                max_tokens=4000,
            )
            print(f"[lifestyle_script_writer] Used model: {model_name}", flush=True)
            break
        except Exception as exc:
            print(f"[lifestyle_script_writer] Model {model_name} failed: {exc}", flush=True)
            last_exc = exc
            continue
    if response is None:
        raise RuntimeError(f"All Groq models failed. Last error: {last_exc}")

    raw = response.choices[0].message.content.strip()

    # Strip reasoning tokens and markdown fences
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    # Strip the STORY: line the model is asked to prepend
    raw = re.sub(r"^STORY:.*\n?", "", raw, flags=re.MULTILINE).strip()
    raw = raw.strip()

    scenes: List[Dict[str, Any]] = json.loads(raw)
    scenes = [s for s in scenes if isinstance(s, dict)]

    # Persona anchors — injected if model forgets to include the person
    PERSONA_ANCHORS = [
        "A well-dressed man in a dark bespoke suit",
        "A composed, well-dressed man",
        "A man in a tailored dark jacket",
        "A sharply dressed man",
    ]
    LOCATION_ANCHORS = [
        "steps from a private jet onto the tarmac",
        "walks slowly through the space, unhurried, at ease",
        "stands at the edge, one hand resting lightly on the rail",
        "moves through the scene with quiet authority, the camera tracking at shoulder level",
    ]

    for i, s in enumerate(scenes):
        s["index"]    = i
        s["duration"] = 5  # API only accepts 5s or 10s; 5s per scene is correct
        s.setdefault("camera_move",    "tracking shot")
        s.setdefault("mood",           "dramatic")
        s.setdefault("scene_location", "")
        s.setdefault("voiceover_text", "")

        # ── Person-presence guard ─────────────────────────────────────────────
        # If the model generated a property description with no person, prepend one.
        vp = s.get("visual_prompt", "")
        person_words = ["man", "woman", "person", "figure", "he ", "she ", "their ", "his ", "her "]
        has_person = any(w in vp.lower() for w in person_words)
        if not has_person and vp:
            anchor = PERSONA_ANCHORS[i % len(PERSONA_ANCHORS)]
            action = LOCATION_ANCHORS[i % len(LOCATION_ANCHORS)]
            s["visual_prompt"] = (
                f"{anchor} {action}. {vp}"
            )

        # Map to the field name the pipeline uses
        if "narration" not in s:
            s["narration"] = s.get("voiceover_text", "")
        if "visual_description" not in s:
            s["visual_description"] = s.get("visual_prompt", "")

    return scenes


if __name__ == "__main__":
    import sys
    sheet     = sys.argv[1] if len(sys.argv) > 1 else "skill_sheets/luxury_elite_persona.txt"
    situation = sys.argv[2] if len(sys.argv) > 2 else ""
    scenes    = write_lifestyle_script(Path(sheet), situation=situation)
    print(json.dumps(scenes, indent=2))


