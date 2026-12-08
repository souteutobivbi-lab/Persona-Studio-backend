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
# Updated Dec 2026: llama-3.1-70b, llama-3.3-70b, gemma2-9b, llama-4-scout/maverick all decommissioned
GROQ_MODELS = [
    "openai/gpt-oss-120b",       # primary — trim prompt to stay under 8000 TPM
    "minimaxai/minimax-m2.5",    # added Apr 2026, large context
    "moonshotai/kimi-k2-instruct", # large context fallback
    "llama3-70b-8192",           # older but stable
    "llama3-8b-8192",            # small fast fallback
]

# Max chars of skill sheet to send — keeps total prompt under ~7500 tokens
SKILL_SHEET_MAX_CHARS = 3500

SYSTEM_PROMPT = """You are a director writing a short film — not a mood board.
The scenes are ACTS of ONE story. When played in sequence they form a complete
narrative with a beginning, middle and end. The persona is the protagonist.

OUTPUT FORMAT: Return ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.
The number of scenes is specified in the user message — follow it exactly.

Each scene object has EXACTLY these keys:
  "index"           : integer starting from 0
  "visual_prompt"   : string, max 150 words — describes what the AI video model renders
  "voiceover_text"  : string, 20-35 words — the persona speaking THIS SCENE'S line of the story
  "duration"        : 5
  "camera_move"     : one of: "slow push-in", "slow pull-back", "tracking shot", "gentle pan", "over-shoulder"
  "mood"            : one of: "dramatic", "serene", "powerful", "intimate", "epic"
  "scene_location"  : one line naming the location (e.g. "Private jet cabin, 41,000 feet")

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCENE 1 — ALWAYS A HOOK QUESTION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Scene index 0 voiceover MUST open with a direct question the audience has
asked themselves but never heard answered. Start with one of these forms:
  "Have you ever wondered why..."
  "Why do some people..."
  "What if I told you..."
  "Do you know why..."

The hook must be SHORT. One or two sentences. Stops the scroll instantly.
Never start with a statement. Never start with the persona introducing themselves.

EXAMPLE good hooks:
  "Have you ever wondered why some people keep getting richer — no matter what happens?"
  "Why do most people retire with nothing — even when they earned well?"
  "What if the one thing stopping you from wealth is a single document you never wrote?"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NARRATIVE STRUCTURE — ONE STORY, N ACTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Scene 0: Hook question — grabs attention, poses the problem
Scenes 1 to N-2: Body — the lesson, the evidence, the method
Scene N-1: Close — the truth, the application, one sentence that lands

All voiceover lines, read in order, must tell that story as a complete arc.
If you read only the voiceovers one after another, they should read like a short
first-person story — not unrelated observations.

EXAMPLE of a coherent 2-scene story arc (wealth theme):
  Scene 0 voiceover: "Have you ever wondered why the rich keep getting richer — no matter what the economy does?"
  Scene 1 voiceover: "It is not luck. They wrote their rules before markets moved. That document is the difference."

EXAMPLE of a coherent 3-scene story arc (wealth theme):
  Scene 0 voiceover: "Why do most people never build real wealth — even when they earn good money?"
  Scene 1 voiceover: "Because they buy things before they write rules. Write the rules first. What to buy. How much. When to sell."
  Scene 2 voiceover: "The people who follow their rules when things get hard — those are the ones who compound. That is the whole method."

EXAMPLE of a BAD disconnected script (REJECTED):
  Scene 0 voiceover: "The jet is the fastest way to think."
  Scene 1 voiceover: "The yacht is where it all makes sense."
  → These lines have no story and no hook. NEVER do this.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VOICEOVER RULES — READ BEFORE WRITING ANY voiceover_text
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

RULE 1 — NO SCENE REFERENCES:
The voiceover NEVER mentions where the persona is or what they are doing visually.
FORBIDDEN: "as I step off", "here on the yacht", "sitting in this jet",
           "on the terrace", "as I drive", "standing here", "on board".
The viewer can see the scene. The voiceover teaches — it does not describe.

RULE 2 — GLOBAL, NO INSTITUTIONS:
Never name a national institution, government body, or country-specific regulator.
No "Federal Reserve", "Bank of England", "SEC", "HMRC", or similar.
Cite researchers and Nobel laureates by name only (e.g. "Markowitz, Nobel 1990").
Principles must apply equally to a viewer in Lagos, Singapore, São Paulo, or London.

RULE 3 — LANGUAGE LEVEL 3-4:
Write at Level 3-4 English. Short sentences. Common, everyday words only.
No complex vocabulary. No long clauses. If a 20-year-old in a second language
can follow it on first listen, the script is correct.
The lesson can be sophisticated. The language must be simple.

RULE 4 — FIRST PERSON, CONVERSATIONAL:
Direct, never boastful. Never states a price. Never uses "luxury", "amazing",
"incredible", "stunning". Measured, dry when appropriate. Never trying too hard.
20-35 words per scene.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LOCATION VARIETY — USE ALL OF THESE, ROTATE EACH VIDEO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Do NOT default to jet exterior + yacht every time. Pick from this full list:
  - Inside private jet cabin (seated, turns to camera)
  - Driving a luxury car (one hand on wheel, glances to camera)
  - Superyacht deck (walking toward camera, stern railing)
  - Private jet air-stairs (descending, turns at bottom)
  - Helicopter interior (turns from window to camera)
  - Penthouse terrace at night (city lights behind)
  - Private estate gravel drive (walks toward camera)
  - Michelin restaurant table (leans forward, speaks to camera)
  - Family office / private library (seated in armchair)
  - Hotel presidential suite (stands by floor-to-ceiling window)
  - Chauffeur car rear seat (speaks to camera, city passing behind)
  - Private airport lounge (walks through, face toward camera)

Each scene in one video should be a DIFFERENT location from this list.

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
- Waist-up or 3/4 shot — face must be large enough for lip sync
- "natural speed", "face toward camera", "addressing the viewer"
- Light description — the AI needs to render lips clearly
"""


def write_lifestyle_script(
    skill_sheet_path: Path,
    situation: str = "",
    num_scenes: int = 4,
) -> List[Dict[str, Any]]:
    """
    Read a lifestyle persona skill sheet and generate an n-scene cinematic
    video script where the persona is physically present and active in every scene.
    num_scenes controls how many acts the story is broken into (2-6).
    """
    skill_sheet_full = Path(skill_sheet_path).read_text(encoding="utf-8")
    # Trim to essential sections to stay within model TPM limits
    # Keep role, scene types, voice/tone, script structure — drop research sources & topic banks
    skill_sheet = skill_sheet_full[:SKILL_SHEET_MAX_CHARS]
    if len(skill_sheet_full) > SKILL_SHEET_MAX_CHARS:
        skill_sheet += "\n[...skill sheet truncated for brevity — use the above context to write scenes...]"
    n = max(2, min(int(num_scenes), 6))
    indices = ", ".join(str(x) for x in range(n))

    if situation:
        story_instruction = (
            f'The story is about: "{situation}". '
            f'Build all {n} scenes as a narrative arc around this specific moment or theme. '
            f'The {n} voiceovers must tell this story from start to finish.'
        )
    else:
        story_instruction = (
            "Choose ONE story this persona lived — a specific day, trip, or experience "
            f"from their skill sheet. Build all {n} scenes as a {n}-act narrative arc of that story. "
            f"The {n} voiceovers must read as one continuous first-person account when played in sequence."
        )

    user_msg = (
        f"Write a {n}-scene short film script — ONE story, {n} acts.\n\n"
        "STEP 1: Decide the story. Write it as one sentence before the JSON:\n"
        "  'STORY: [one sentence describing the narrative arc]'\n\n"
        f"STEP 2: Break the story into exactly {n} scenes (index {indices}), each at a different "
        "location, each advancing the narrative.\n\n"
        f"⚠️  THE {n} VOICEOVERS MUST CONNECT:\n"
        "   Reading them in order must tell the full story.\n"
        "   Each line must reference or lead into the next.\n"
        f"   FORBIDDEN: {n} standalone observations with no narrative link.\n\n"
        "⚠️  EVERY visual_prompt MUST start with the PERSON:\n"
        "   'A well-dressed man in a dark bespoke suit [action]...'\n"
        "   NEVER start with camera moves or environment descriptions.\n\n"
        + story_instruction + "\n\n"
        "RULES:\n"
        f"1. {n} DIFFERENT locations — pick from the full location list in the system prompt. No repeats.\n"
        "2. Person physically present, face toward camera, waist-up or 3/4 shot in every scene.\n"
        "3. voiceover_text: 20-35 words, first-person, simple language (Level 3-4 English).\n"
        f"4. The {n} voiceovers form ONE coherent story arc — not {n} separate thoughts.\n"
        f"5. Scene 0 voiceover MUST be a hook question ('Have you ever wondered...', 'Why do...', 'What if...').\n"
        "6. Voiceover NEVER mentions the location, what the persona is doing, or any national institution.\n"
        f"7. Return EXACTLY {n} scene objects in the JSON array — no more, no less.\n\n"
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

    # Enforce exact scene count — trim if model over-generated, pad if under
    scenes = scenes[:n]
    while len(scenes) < n:
        base = scenes[-1].copy() if scenes else {}
        base["visual_prompt"]   = ""
        base["voiceover_text"]  = ""
        base["scene_location"]  = ""
        scenes.append(base)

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
