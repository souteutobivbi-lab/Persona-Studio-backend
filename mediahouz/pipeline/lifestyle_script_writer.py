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

SYSTEM_PROMPT = """You are writing a short teaching video for a wealth educator.
The scenes are ACTS of ONE lesson: a hook, a lesson, a close. The persona TEACHES
the viewer directly. The persona never tells a personal story about themselves.

OUTPUT FORMAT: Return ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.
The number of scenes is specified in the user message — follow it exactly.

Each scene object has EXACTLY these keys:
  "index"           : integer starting from 0
  "visual_prompt"   : string, max 150 words — describes what the AI video model renders
  "voiceover_text"  : string, 10-13 words MAXIMUM — fits within a 5s clip; never uses "I" or "my"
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
  "What if the one thing..."
  "Do you know why..."

The hook must be SHORT. One sentence. Stops the scroll instantly.
Never start with a statement. Never start with the persona introducing themselves.

EXAMPLE good hooks:
  "Have you ever wondered why some people keep getting richer — no matter what happens?"
  "Why do most people retire with nothing — even when they earned well?"
  "What if the one thing stopping you from wealth is a single document you never wrote?"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LESSON STRUCTURE — HOOK, LESSON, CLOSE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Pick ONE wealth lesson. Teach it in this order across the scenes:

Scene 0 (HOOK): a question that poses the problem.
Middle scenes (LESSON): the ONE action the viewer can take. Specific and practical.
Last scene (CLOSE): the result of doing it, or the truth that makes it stick.

With 2 scenes: Scene 0 = hook, Scene 1 = the action AND its result in one line.
With 3 scenes: Scene 0 = hook, Scene 1 = the action, Scene 2 = the result.
With 4+ scenes: hook, then one step of the lesson per scene, then the close.

Every video must leave the viewer with ONE thing they can DO. Not inspiration.
Instruction. Reading the voiceovers in order must feel like one tiny lesson.

EXAMPLE 2-scene lesson:
  Scene 0: "Why do most people earn well but never build wealth?"
  Scene 1: "They spend first. Pay yourself first, then invest it every month."

EXAMPLE 3-scene lesson:
  Scene 0: "Have you ever wondered why solving one problem can create lasting wealth?"
  Scene 1: "Find a problem people pay to fix. Build one simple solution for it."
  Scene 2: "Then make it work for more people. That is how wealth grows."

EXAMPLE of a BAD script (REJECTED) — personal story, no lesson:
  Scene 0: "Have you ever wondered why solving one problem creates lasting wealth?"
  Scene 1: "Because I turned that problem into a product that scaled globally."
  → Uses "I", tells a personal story, and gives the viewer nothing to do. NEVER do this.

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

RULE 4 — SHORT, PUNCHY, TEACHING THE VIEWER:
10-13 words MAXIMUM per scene. It must land in about 5 seconds when spoken calmly.
Direct, never boastful. No "luxury", "amazing", "incredible", "stunning".
Think: billboard copy, not a paragraph. Every word must earn its place.

RULE 5 — NEVER "I", NEVER A PERSONAL STORY:
The voiceover NEVER uses "I", "I'm", "I've", "my", "me", "we", "our" or "us".
It NEVER says what the persona did, built, bought or achieved ("I turned...",
"I built...", "my first..."). No claims about the persona's own past at all.
Speak TO the viewer: use "you", "your", or plain statements and commands.
  GOOD: "Pay yourself first. Invest it every month, before you spend."
  GOOD: "Most people buy before they plan. Write the rules first."
  BAD:  "I turned that problem into a product that scaled globally."

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LOCATION VARIETY — USE ALL OF THESE, ROTATE EACH VIDEO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Do NOT default to jet exterior + yacht every time. Pick from this full list.
The persona is always STILL (standing or seated) and faces the camera:
  - Inside private jet cabin (seated in a leather seat, facing camera)
  - Rear seat of a chauffeur car (seated, facing camera, city softly passing behind)
  - Superyacht deck (standing still at the stern railing, facing camera)
  - Beside a private jet on the apron (standing still, jet behind)
  - Helicopter interior (seated, facing camera, skyline in the window)
  - Penthouse terrace at night (standing still, city lights behind)
  - Private estate front steps (standing still, manor behind)
  - Michelin restaurant table (seated, leans slightly forward, facing camera)
  - Family office / private library (seated in armchair, facing camera)
  - Hotel presidential suite (standing still by floor-to-ceiling window)
  - Private airport lounge (seated or standing still, facing camera)
  - Luxury car parked at a marina or hotel entrance (standing beside it, facing camera)

Each scene in one video should be a DIFFERENT location from this list.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
HOW TO WRITE A VISUAL PROMPT — FACE TOWARD CAMERA, BODY MOVING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The persona is LIP-SYNCED, so the persona stays nearly STILL and faces the camera.
The MOTION comes from the world around them: other people moving in the background,
water, traffic, engines, light, and a slow camera push-in. The persona only makes small
natural movements: a slight nod, a small hand gesture, a breath.

WRONG: "Man strides toward the camera across the tarmac."      (walking breaks lip sync)
WRONG: "Man turns from the ocean to face the camera."          (head turns break lip sync)
RIGHT: "Medium shot from the waist up, a well-dressed man in a dark bespoke suit stands
        still at the superyacht stern railing, facing the camera, head upright, small
        hand gesture, guests moving softly out of focus behind him, wake and horizon,
        golden Mediterranean light, slow push-in"
RIGHT: "Medium shot, a well-dressed man in a dark bespoke suit sits in a leather seat
        inside a private jet cabin, facing the camera, head level, a flight attendant
        passing softly out of focus behind him, warm cabin light, slow push-in"

ALWAYS in every visual_prompt:
- Persona standing or seated STILL. NEVER walking, striding, descending, driving or turning.
- Face toward the camera, almost straight on (slight 3/4 angle at most), head upright.
- Waist-up medium shot: the face must be large for lip sync.
- Other people softly out of focus in the background, doing something natural.
- Light description so lips and eyes render clearly.
"""


# Pronouns the voiceover must never use (no personal stories, speak TO the viewer)
_FIRST_PERSON_RE = re.compile(
    r"\b(I|I'm|I've|I'll|I'd|my|me|mine|myself|we|we're|we've|our|ours|us|let's)\b",
    re.IGNORECASE,
)


def _first_person_violations(scenes) -> List[int]:
    """Return indices of scenes whose voiceover uses first-person words."""
    return [
        i for i, sc in enumerate(scenes)
        if _FIRST_PERSON_RE.search(str(sc.get("voiceover_text", "")))
    ]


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
            f'The lesson is about: "{situation}". '
            f'Teach it across all {n} scenes: hook, lesson, close.'
        )
    else:
        story_instruction = (
            "Choose ONE wealth lesson from the skill sheet's teaching pillars. "
            f"Teach it across all {n} scenes: hook, lesson, close."
        )

    user_msg = (
        f"Write a {n}-scene teaching video script. ONE lesson, {n} scenes.\n\n"
        "STEP 1: Write the lesson as one sentence before the JSON:\n"
        "  'LESSON: [the one thing the viewer will learn to do]'\n\n"
        f"STEP 2: Split it into exactly {n} scenes (index {indices}): "
        "hook question, then the lesson, then the close. Each scene at a different location.\n\n"
        "EVERY visual_prompt MUST start with the PERSON:\n"
        "   'A well-dressed man in a dark bespoke suit [action]...'\n"
        "   NEVER start with camera moves or environment descriptions.\n\n"
        + story_instruction + "\n\n"
        "RULES:\n"
        f"1. {n} DIFFERENT locations from the location list in the system prompt. No repeats.\n"
        "2. Person standing or seated STILL (never walking or turning away), face toward camera, waist-up shot in every scene.\n"
        "3. voiceover_text: 10-13 words MAXIMUM per scene, simple Level 3-4 English.\n"
        "4. Scene 0 MUST be a hook question ('Have you ever wondered...', 'Why do...').\n"
        "5. The middle scene(s) give ONE practical action the viewer can take.\n"
        "6. The last scene gives the result or the truth that closes the lesson.\n"
        "7. NEVER use I, my, me, we, our or us. NEVER describe what the persona did or built. Speak TO the viewer.\n"
        "8. NEVER mention the location, what the persona is doing, or any national institution.\n"
        f"9. Return EXACTLY {n} scene objects in the JSON array. No more, no less.\n\n"
        "Return the LESSON line, then ONLY the JSON array. No other text.\n\n"
        "SKILL SHEET:\n" + skill_sheet
    )

    client = Groq(api_key=GROQ_KEY)

    def _call_llm(messages):
        last_exc = None
        for model_name in GROQ_MODELS:
            try:
                resp = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=0.85,
                    max_tokens=4000,
                )
                print(f"[lifestyle_script_writer] Used model: {model_name}", flush=True)
                return resp.choices[0].message.content.strip()
            except Exception as exc:
                print(f"[lifestyle_script_writer] Model {model_name} failed: {exc}", flush=True)
                last_exc = exc
        raise RuntimeError(f"All Groq models failed. Last error: {last_exc}")

    def _parse(raw_text: str) -> List[Dict[str, Any]]:
        r = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
        r = re.sub(r"^```[a-zA-Z]*\n?", "", r)
        r = re.sub(r"\n?```$", "", r)
        r = re.sub(r"^(STORY|LESSON):.*\n?", "", r, flags=re.MULTILINE).strip()
        return [x for x in json.loads(r) if isinstance(x, dict)]

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": user_msg},
    ]
    raw = _call_llm(messages)
    scenes = _parse(raw)

    # Enforce: no first-person / personal-story voiceovers. Retry once with a correction.
    bad = _first_person_violations(scenes)
    if bad:
        print(f"[lifestyle_script_writer] First-person voiceover in scenes {bad} — retrying once", flush=True)
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": (
                f"Scenes {bad} use I / my / me / we / our / us, or describe what the persona did. "
                "Rewrite the full JSON array. Every voiceover_text must speak TO the viewer "
                "(you / your / plain statements). No personal story. Keep the hook question, "
                "the one practical action, and the close. Return ONLY the JSON array."
            )},
        ]
        try:
            scenes = _parse(_call_llm(messages))
        except Exception as exc:
            print(f"[lifestyle_script_writer] Retry failed ({exc}) — keeping first draft", flush=True)
            scenes = _parse(raw)

    # Persona anchors — injected if model forgets to include the person
    PERSONA_ANCHORS = [
        "A well-dressed man in a dark bespoke suit",
        "A composed, well-dressed man",
        "A man in a tailored dark jacket",
        "A sharply dressed man",
    ]
    LOCATION_ANCHORS = [
        "sits still in a leather seat, facing the camera, head upright",
        "stands still, facing the camera, head upright, small natural hand gesture",
        "stands still beside the railing, facing the camera, head level",
        "sits still, facing the camera, slight lean forward, head upright",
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


# ══════════════════════════════════════════════════════════════════════════════
#  VLOG MODE — the host does a real activity (cooking, shopping...) and a
#  voiceover narrates over silent footage. No lip sync, so the host may look
#  at the task, move, or turn away. Nothing here is tied to the wealth niche.
# ══════════════════════════════════════════════════════════════════════════════

_VLOG_KEYWORDS = (
    "vlog", "kitchen", "cooking", "cook ", "stove", "recipe", "shopping", "boutique",
    "grocery", "supermarket", "morning routine", "day in the life", "get ready with me",
    "unboxing", "haul", "farmers market", "street market", "baking",
)

# Sent to Kling as negative_prompt for vlog clips (other models ignore it)
VLOG_NEGATIVE = (
    "slow motion, speed ramp, face morphing, changing face, different person, distorted hands, "
    "extra fingers, extra arms, warped utensils, floating objects, plastic skin, talking, lip movement, "
    "text, subtitles, watermark, logo, readable brand names, flicker, jitter, sudden camera cut, "
    "cartoon, CGI look, blurry face"
)


def is_vlog_request(situation: str = "", mode: str = "") -> bool:
    """True when the user asked for a vlog (explicit mode, or the brief reads like one)."""
    if (mode or "").lower() == "vlog":
        return True
    text = (situation or "").lower()
    return bool(text) and any(k in text for k in _VLOG_KEYWORDS)


_SHEET_LINE_RE = re.compile(r"^\s*(#{1,4}\s|[-*\u2022]\s|\d+[.)]\s|[A-Z][A-Z &/]{3,}:?\s*$)", re.MULTILINE)


def _looks_like_skill_sheet(text: str) -> bool:
    """A persona skill sheet is long and structured (headings, bullets). A brief is a few paragraphs of prose."""
    t = (text or "").strip()
    return len(t) > 4000 or len(_SHEET_LINE_RE.findall(t)) >= 10


def vlog_brief_from(situation: str = "", skill_text: str = "", mode: str = "") -> str:
    """
    Return the vlog brief to write from, or "" if this is not a vlog request.
    The brief can be typed in the situation field OR pasted into the skill-sheet text box.
    A real persona skill sheet (long / structured) is left alone and never treated as a brief.
    """
    sit = (situation or "").strip()
    st = (skill_text or "").strip()
    brief_like = st if (st and not _looks_like_skill_sheet(st)) else ""
    if (mode or "").lower() == "vlog":
        return (sit + "\n" + (brief_like or st[:1200])).strip()
    if is_vlog_request(sit):
        return (sit + ("\n" + brief_like if brief_like else "")).strip()
    if brief_like and is_vlog_request(brief_like):
        return brief_like
    return ""


def _subject_word(character_description: str) -> str:
    """'woman' / 'man' / 'person', taken from the persona's own description."""
    d = (character_description or "").lower()
    fem = re.search(r"\b(woman|female|girl|lady|she|her)\b", d)
    mal = re.search(r"\b(man|male|boy|guy|he|his)\b", d)
    if fem and not mal:
        return "woman"
    if mal and not fem:
        return "man"
    return "person"


VLOG_SYSTEM_PROMPT = """You write short vlog scripts for a lifestyle influencer.
A vlog scene is the host doing ONE real, ordinary thing (cooking a dish, shopping, getting ready)
while a voiceover narrates over silent footage. The scenes are consecutive moments of the SAME activity,
in order, each about 5 seconds long.

The user's brief may be written like a video-generation prompt. Take the ACTIVITY and the SETTING from it
and follow them. Ignore technical instructions in it (duration, aspect ratio, camera specs, negative prompts).

OUTPUT: ONLY a valid JSON array. No markdown, no commentary, no <think> blocks.
Each scene object has EXACTLY these keys:
  "index"          : integer from 0
  "visual_prompt"  : string, max 110 words
  "voiceover_text" : string, 10-13 words
  "duration"       : 5
  "camera_move"    : one of "slow push-in", "slow pull-back", "tracking shot", "gentle pan", "handheld"
  "mood"           : one of "serene", "intimate", "dramatic", "powerful", "epic"
  "scene_location" : short place name, e.g. "Home kitchen"

visual_prompt rules:
- Start with the subject word you are given, e.g. "The woman ..." or "The man ...". Never use a different
  gender or an invented description. Do NOT describe face, hair, skin or clothes: the persona image supplies them.
- ONE clear physical action per scene, at normal real-time speed (stirring, adding seasoning, lifting an item,
  tasting, walking slowly between shelves). Each scene is the NEXT step of the same activity.
- Real visible detail from the setting: ingredients, tools, shelves, steam, textures.
- The host looks at the task, not the camera, and does not speak: mouth relaxed or closed.
- Say the camera angle and the light (for example: "chest-height handheld medium shot, three-quarter angle,
  warm window light on the left").
- No readable text, signs, logos or brand names anywhere in frame.

voiceover_text rules:
- 10-13 words. Level 3-4 English: short sentences, everyday words.
- The influencer's own warm, relaxed voice. First person is natural here ("I", "my").
- Scene 0 hooks the viewer in one line. Middle scenes narrate the step or give one quick tip.
  The last scene lands the payoff or a simple sign-off.
- Never mention "scene", "video", "camera" or the AI. No brand names. No national institutions.
"""


def write_vlog_script(
    situation: str,
    num_scenes: int = 4,
    character_description: str = "",
    voice_tone: str = "",
) -> List[Dict[str, Any]]:
    """Vlog script from the user's own brief. Fails loudly instead of returning generic scenes."""
    n = max(2, min(int(num_scenes), 6))
    subject = _subject_word(character_description)
    brief = (situation or "").strip()[:1800]
    if not brief:
        raise ValueError("A vlog needs a brief: say what the host is doing (e.g. cooking jollof rice).")

    user_msg = (
        f"Write a {n}-scene vlog script. Return exactly {n} scene objects (index 0 to {n - 1}).\n"
        f"Subject word to use in every visual_prompt: \"The {subject}\".\n"
        + (f"Host voice and tone: {voice_tone}\n" if voice_tone else "")
        + "\nBRIEF FROM THE USER:\n" + brief + "\n\nReturn ONLY the JSON array."
    )
    messages = [{"role": "system", "content": VLOG_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg}]

    client = Groq(api_key=GROQ_KEY)

    def _call(msgs):
        last = None
        for model_name in GROQ_MODELS:
            try:
                r = client.chat.completions.create(model=model_name, messages=msgs,
                                                   temperature=0.8, max_tokens=3000)
                print(f"[vlog_script_writer] Used model: {model_name}", flush=True)
                return r.choices[0].message.content.strip()
            except Exception as exc:
                print(f"[vlog_script_writer] Model {model_name} failed: {exc}", flush=True)
                last = exc
        raise RuntimeError(f"All Groq models failed. Last error: {last}")

    def _parse(raw_text: str) -> List[Dict[str, Any]]:
        r = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
        r = re.sub(r"^```[a-zA-Z]*\n?", "", r)
        r = re.sub(r"\n?```$", "", r)
        a, b = r.find("["), r.rfind("]")
        if a != -1 and b > a:
            r = r[a:b + 1]
        return [x for x in json.loads(r) if isinstance(x, dict)]

    def _problems(sc: List[Dict[str, Any]]) -> List[int]:
        bad = []
        for i, x in enumerate(sc):
            words = len(str(x.get("voiceover_text", "")).split())
            if words < 5 or words > 16 or not str(x.get("visual_prompt", "")).strip():
                bad.append(i)
        if len(sc) != n:
            bad = list(range(len(sc)))
        return bad

    raw = _call(messages)
    scenes = _parse(raw)
    bad = _problems(scenes)
    if bad:
        print(f"[vlog_script_writer] Scenes {bad} off-spec - retrying once", flush=True)
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": (
                f"Fix this. Return exactly {n} scenes. Each voiceover_text must be 10-13 words and each "
                "visual_prompt non-empty and starting with the subject word. Return ONLY the JSON array.")},
        ]
        try:
            scenes = _parse(_call(messages))
        except Exception as exc:
            print(f"[vlog_script_writer] Retry failed ({exc}) - keeping first draft", flush=True)

    scenes = scenes[:n]
    if not scenes:
        raise RuntimeError("The script writer returned no scenes. Try again.")
    while len(scenes) < n:   # model under-delivered: repeat the last step rather than inventing a different story
        last = dict(scenes[-1])
        last["voiceover_text"] = ""
        scenes.append(last)

    for i, sc in enumerate(scenes):
        sc["index"] = i
        sc["duration"] = 5
        sc["vlog"] = True
        sc.setdefault("camera_move", "handheld")
        sc.setdefault("mood", "serene")
        sc.setdefault("scene_location", "Vlog location")
        sc.setdefault("voiceover_text", "")
        vp = str(sc.get("visual_prompt", ""))
        if vp and subject not in vp.lower()[:120] and not any(w in vp.lower()[:120] for w in ("host", "person", "man", "woman")):
            sc["visual_prompt"] = f"The {subject} is the subject of this shot. {vp}"
        sc["narration"] = sc["voiceover_text"]
        sc["visual_description"] = sc["visual_prompt"]
    return scenes


if __name__ == "__main__":
    import sys
    sheet     = sys.argv[1] if len(sys.argv) > 1 else "skill_sheets/luxury_elite_persona.txt"
    situation = sys.argv[2] if len(sys.argv) > 2 else ""
    scenes    = write_lifestyle_script(Path(sheet), situation=situation)
    print(json.dumps(scenes, indent=2))
