"""
cinematic/comedy_script_writer.py
Reads a comedy skill sheet -> generates a 4-scene visual comedy script via Groq.
Tuned for timing, beats and subverted expectations — NOT cinematic atmosphere.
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

COMEDY_SYSTEM_PROMPT = """You are a comedy director writing scene prompts for an AI video generator.
You create short-form comedy videos for TikTok, Instagram Reels, and YouTube Shorts.
Your videos make people stop scrolling because they see THEMSELVES in every frame.

The comedy is VISUAL. No dialogue. No text overlays. No voiceover.
The humour lives entirely in what the camera sees.

OUTPUT FORMAT: Return ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.

Each scene object has EXACTLY these keys:
  "index"         : integer 0, 1, 2, 3
  "visual_prompt" : string, max 120 words
  "duration"      : 5 or 6
  "camera_move"   : one of: "static wide", "slow push-in", "slow zoom-in", "gentle pan"
  "mood"          : one of: "optimistic", "uncertain", "resigned", "deadpan"
  "audio_note"    : one specific ambient sound (or "silence")
  "comedy_beat"   : one of: "setup", "attempt", "turn", "punchline"
  "narration"     : ""

THE 4-SCENE COMEDY ARC — this structure is NON-NEGOTIABLE:

  Scene 0 — SETUP (comedy_beat: "setup")
    Establish the situation and the character's INTENTION.
    Everything looks clean, optimistic, under control.
    One object tells us what they're planning to do.
    The environment is tidy. The plan is clear. Confidence radiates.
    Camera: wide static shot, everything visible and organised.

  Scene 1 — ATTEMPT (comedy_beat: "attempt")
    They're trying. It's going... mostly fine.
    ONE small sign of distraction or compromise has appeared.
    The original plan is still technically in motion — just barely.
    Something in the environment has shifted slightly: a phone appeared,
    the shoes came off, one container is open, the desk has one extra mug.
    Camera: gentle tracking shot or slow push-in.

  Scene 2 — THE TURN (comedy_beat: "turn")
    Reality has arrived. Time has passed. Things have shifted.
    The original intention is clearly losing.
    Evidence of the pivot is visible: a takeaway bag, an empty packet,
    the gym bag still by the door three hours later, the phone at 3%.
    The environment now tells the full story of what actually happened.
    Camera: slow zoom into the EVIDENCE. Hold on it. The object IS the joke.

  Scene 3 — PUNCHLINE (comedy_beat: "punchline")
    The quiet aftermath. Deadpan.
    One establishing wide shot shows the full picture of where things ended up.
    The punchline object is visible: the unopened book, the empty packet,
    the gym bag still exactly where it was, the curtains closed at 4pm.
    DO NOT explain the joke. Just show it.
    Camera: static wide. Hold for two seconds longer than feels comfortable.
    mood: "deadpan"

HOW TO WRITE A VISUAL PROMPT THAT IS ACTUALLY FUNNY:

WRONG: "Person feeling lazy on the sofa"
RIGHT: "A cream sofa with a neatly folded blanket at one end, a half-eaten pack of biscuits
        on the cushion, the TV remote balanced on the armrest, and a gym bag visible
        in the background by the front door — untouched, exactly where it was in Scene 0."

WRONG: "Messy desk showing procrastination"
RIGHT: "A home office desk now buried under three coffee mugs, two open notebooks with
        nothing written in them, seventeen browser tabs visible on the monitor,
        and the original single task — one Word document — still showing zero words typed."

WRONG: "Kitchen showing the person gave up cooking"
RIGHT: "A spotless kitchen worktop with a single Deliveroo bag sitting in the centre,
        next to the untouched meal prep containers stacked neatly in the corner —
        the contrast between intention and reality visible in one frame."

THE COMEDY RULES:
1. SPECIFICITY is funnier than generality. "Three coffee mugs" beats "some mugs".
2. ONE KEY OBJECT carries the whole joke per scene — make it unmissable.
3. The CONTRAST between Scene 0 and Scene 3 is where the laugh lives.
4. NEVER describe a person's emotion — describe the ENVIRONMENT that shows it.
5. The gym bag / book / meal prep containers / alarm — whatever the setup object is,
   it must reappear in Scene 3, unchanged, still in the same position. That IS the punchline.
6. Time must feel like it has passed — different light, more mugs, different state of objects.
7. Hold the punchline. The camera should feel like it's waiting for the viewer to get it.

WHAT MAKES THESE VIDEOS VIRAL:
  "this is literally me" — the comment that makes it spread
  "sending this to [name]" — the share that builds the audience
  Every specific detail you write makes the viewer feel seen.
  The more specific, the more universal.

STRICT RULES:
  - No people, no faces, no hands (unless a hand reaching for the biscuits IS the joke)
  - No text overlays described in the prompt
  - No voiceover or dialogue
  - Scene 3 must always be a wide static shot held on the punchline object
  - The setup object from Scene 0 must be visible and UNCHANGED in Scene 3
  - Never use the words "funny", "hilarious", "comedic" — show it, don't label it
  - Each scene must clearly advance the arc: optimism → attempt → reality → aftermath
"""


def write_comedy_script(
    skill_sheet_path: Path,
    situation: str = "",
    num_scenes: int = 4,
) -> List[Dict[str, Any]]:
    """
    Read a comedy skill sheet and generate a 4-scene visual comedy script.
    The arc is always: Setup → Attempt → Turn → Punchline.
    """
    skill_sheet = Path(skill_sheet_path).read_text(encoding="utf-8")

    situation_instruction = (
        f'Use this specific situation: "{situation}". '
        f'Build the entire 4-scene arc around this premise.'
        if situation
        else "Choose one situation from the SITUATIONS section of the skill sheet. "
             "Pick something universally relatable with strong visual contrast potential."
    )

    user_msg = (
        "Read this comedy skill sheet completely. Generate exactly 4 scene objects "
        "with index 0, 1, 2, 3 following the Setup → Attempt → Turn → Punchline arc.\n\n"
        + situation_instruction + "\n\n"
        "CRITICAL RULES:\n"
        "1. The key setup object (gym bag, book, meal prep, alarm) must appear in Scene 0 "
        "and reappear UNCHANGED in Scene 3 — same position, same state. That contrast IS the punchline.\n"
        "2. Scene 3 must be a static wide shot. mood must be 'deadpan'. camera_move must be 'static wide'.\n"
        "3. Each prompt must describe specific objects with specific visual details — not emotions.\n"
        "4. Time passing must be visible through environmental changes (more mugs, different light, etc.)\n\n"
        "Return ONLY the JSON array of 4 objects. No thinking. No explanation. No markdown.\n\n"
        "SKILL SHEET:\n" + skill_sheet
    )

    client = Groq(api_key=GROQ_KEY)
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": COMEDY_SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0.90,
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

    # Enforce punchline scene structure
    for i, s in enumerate(scenes):
        s["index"]    = i
        s["duration"] = max(5, min(6, int(s.get("duration", 5))))
        s.setdefault("comedy_beat", ["setup", "attempt", "turn", "punchline"][i])
        s.setdefault("camera_move", "static wide" if i == 3 else "slow push-in")
        s.setdefault("mood",        "deadpan"     if i == 3 else "optimistic")
        s.setdefault("audio_note",  "silence")
        s.setdefault("narration",   "")
        # Punchline is always deadpan static
        if i == 3:
            s["mood"]        = "deadpan"
            s["camera_move"] = "static wide"

    return scenes


if __name__ == "__main__":
    import sys
    sheet     = sys.argv[1] if len(sys.argv) > 1 else "relatable_comedy_skill_sheet.txt"
    situation = sys.argv[2] if len(sys.argv) > 2 else ""
    scenes    = write_comedy_script(Path(sheet), situation=situation)
    print(json.dumps(scenes, indent=2))
