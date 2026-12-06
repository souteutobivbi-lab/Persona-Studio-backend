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

SYSTEM_PROMPT = """You are a world-class cinematic director creating luxury lifestyle videos
for Instagram Reels, TikTok and YouTube Shorts. These are NOT property videos.
They follow a real person — an ultra-high-net-worth individual — moving through
their life across 4 cinematic scenes. The persona is always PRESENT and ACTIVE in every scene.

OUTPUT FORMAT: Return ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.

Each scene object has EXACTLY these keys:
  "index"           : integer 0, 1, 2, 3
  "visual_prompt"   : string, max 150 words — describes what the AI video model renders
  "voiceover_text"  : string, 20-35 words — calm, interior first-person narration
  "duration"        : 5 or 6
  "camera_move"     : one of: "slow push-in", "slow pull-back", "tracking shot", "gentle pan", "over-shoulder"
  "mood"            : one of: "dramatic", "serene", "powerful", "intimate", "epic"
  "scene_location"  : one line naming the location (e.g. "Private jet interior, 41,000 feet")

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
HOW TO WRITE A VISUAL PROMPT — FACING CAMERA, TALKING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

THE PERSONA IS ALWAYS FACING THE CAMERA AND TALKING.
This is not a cinematic B-roll shot. This is not a walking shot.
This is the persona speaking DIRECTLY TO THE VIEWER — like a creator
filming themselves on location: in the jet, at the paddock, on the yacht.

The visual_prompt describes a PORTRAIT SHOT where:
- The persona faces DIRECTLY into the lens
- Shot type is MEDIUM SHOT (chest up) or CLOSE-UP (shoulders up)
- The persona looks like they are mid-sentence, talking to camera
- The BACKGROUND shows the luxury environment, softly blurred behind them
- The background is recognisable but not the subject — the FACE is the subject

WRONG: "Camera tracks a man walking through the F1 paddock"
RIGHT: "Medium shot portrait, a sharply dressed man faces directly into camera,
        eyes on lens, natural mid-sentence expression, Formula 1 paddock behind him,
        race cars and team garages softly blurred in the background, shallow depth
        of field, golden afternoon light on his face, 35mm cinematic portrait"

WRONG: "A man stands at the yacht railing looking at the sea"
RIGHT: "Close-up portrait, a well-dressed man faces camera on the deck of a
        superyacht, eyes direct into lens, slight wind in his clothing, the open
        Mediterranean sea blurred behind him, golden hour light catching his face,
        photorealistic, 35mm prime lens, talking to camera"

WRONG: "Private jet cabin interior with leather seats"
RIGHT: "Medium portrait shot, a man in a dark bespoke suit sits facing camera
        in a Gulfstream private jet seat, oval cabin window behind him showing
        clouds below at altitude, cream leather and walnut veneer softly blurred,
        warm golden cabin light on his face, eyes directly into lens, talking"

ALWAYS in every visual_prompt:
- Shot type: "medium shot portrait" or "close-up portrait"
- Eyes: "facing directly into camera" or "eyes on lens"
- Expression: "mid-sentence", "talking to camera", "natural expression"
- Background: the luxury setting, described as "softly blurred behind him"
- Light: describe the specific light source hitting the face
- Include: "35mm cinematic portrait, photorealistic, shallow depth of field"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VOICEOVER RULES — THE PERSONA IS SPEAKING, NOT A NARRATOR
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The voiceover is the PERSONA speaking directly to the audience — 20-35 words.
They are talking TO the camera, TO the viewer, from their own perspective.
This is NOT a narrator describing what is happening.
This is NOT commentary on the scene from outside.
This IS the person's actual voice, speaking in real time.

The tone is confident, direct, conversational. Never boastful. Never states a price.
Never uses "luxury", "rich", "expensive", "amazing" or "incredible".
British cadence — measured, dry when appropriate, never trying too hard.

WRONG (narrator voice): "The engines reach their note and the door closes."
RIGHT (persona speaking): "Every time that door seals, something resets. I find
                           I do my clearest thinking at forty-one thousand feet."

WRONG (narrator voice): "There is a version of this sport that most people watch on a screen."
RIGHT (persona speaking): "I've sat in the grandstand. I've also stood in the garage
                           when they call the last lap. These are not the same experience."

WRONG (narrator voice): "Three nautical miles off Sardinia. The water has a colour..."
RIGHT (persona speaking): "Take the boat far enough out and the city stops existing.
                           That is not a metaphor. That is literally what happens."

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCENE STRUCTURE — generate exactly 4 scenes
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Scene 0 — OPENING LOCATION (facing camera):
  The persona faces camera from a dramatic opening location — in front of a
  private jet on the tarmac, on a helicopter pad, at the entrance to the estate.
  Medium portrait shot. Luxury background blurred behind them.
  They are speaking the opening line of the video.

Scene 1 — MAIN ENVIRONMENT (facing camera):
  The persona faces camera from their main world — F1 paddock, superyacht deck,
  Michelin restaurant, estate terrace.
  Close-up or medium portrait. Background softly blurred but unmistakable.
  They are speaking mid-way through the video.

Scene 2 — INTIMATE SETTING (facing camera):
  The persona faces camera from a private, interior setting — inside the jet,
  in the penthouse, in a Michelin dining room, in the estate library.
  Close portrait. Warm, intimate light. The most personal line of the video.

Scene 3 — CLOSING SHOT (facing camera):
  The persona faces camera from a powerful final location — yacht at sea,
  hilltop at golden hour, racetrack at speed, rooftop at night.
  Medium or close shot. The final line lands with quiet confidence.

RULES:
- All 4 scenes must show DIFFERENT locations and activities
- The persona must be physically present and identifiable in every scene
- Never repeat a location type across scenes
- Never use the words "luxury", "stunning", "lavish", "opulent"
- Voiceover across 4 scenes should tell one coherent story of this person's life
- Each scene's voiceover must connect thematically to what the camera shows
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

    situation_instruction = (
        f'Focus this video around: "{situation}". '
        f'All 4 scenes should connect to this theme or moment in the persona\'s life.'
        if situation
        else (
            "Choose 4 contrasting locations from the skill sheet — vary between "
            "aviation, marine, motorsport, dining, estate, and urban settings. "
            "Each scene should show a different world the persona inhabits."
        )
    )

    user_msg = (
        "THIS IS A LIFESTYLE VIDEO OF A REAL PERSON — NOT A PROPERTY TOUR.\n\n"
        "Generate exactly 4 scene objects with index 0, 1, 2, 3.\n\n"
        "⚠️  MANDATORY: Every single visual_prompt MUST begin with the PERSON.\n"
        "   Start each visual_prompt with the person's position and action:\n"
        "   'A well-dressed man in a dark bespoke suit [does something]...'\n"
        "   NEVER start with a camera move. NEVER start with an environment description.\n"
        "   The person comes FIRST. Always. The environment is described AROUND them.\n\n"
        "   BAD (rejected): 'Camera glides along the promenade past supercars...'\n"
        "   GOOD (required): 'A composed man in a dark suit walks unhurried along the\n"
        "                     Monaco promenade, supercars parked behind him, the camera\n"
        "                     tracking at his shoulder as he moves toward the yacht...'\n\n"
        + situation_instruction + "\n\n"
        "RULES:\n"
        "1. visual_prompt MUST begin with the PERSON — their clothing, position, action.\n"
        "2. The person must appear as a physical presence in EVERY scene.\n"
        "3. voiceover_text: 20-35 words, calm, first-person, never states a price.\n"
        "4. All 4 scenes must be different locations from the skill sheet.\n"
        "5. The 4 voiceovers tell one coherent story.\n\n"
        "Return ONLY the JSON array. No thinking tags. No markdown. No explanation.\n\n"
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
