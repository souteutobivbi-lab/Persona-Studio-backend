"""
pipeline/persona_script_writer.py
Reads a persona skill sheet and generates 4 distinct short-form video script options.
Each script follows the structure defined in the skill sheet.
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

SYSTEM_PROMPT = """You are an expert short-form video scriptwriter.
You will be given a persona skill sheet that defines a character, their voice, their content niche,
their script structure, example scripts, and topics.

Your job is to generate 4 DISTINCT short-form video scripts for this persona.

RULES:
- Each script must follow the EXACT structure defined in the skill sheet
- Each script must sound like the persona described — their voice, tone, and style
- Each script must cover a DIFFERENT topic from the topics bank
- Scripts should be 100-140 words each (never shorter than 90, never longer than 160)
- Write in PARAGRAPH style — no lists, no bullet points, no stage directions
- NO emojis unless the skill sheet explicitly uses them
- Each script must feel complete and ready to record — not a draft
- Never start two scripts with the same opening word or format

OUTPUT FORMAT: Return ONLY a valid JSON array of 4 objects. No markdown. No commentary.

Each object has exactly these keys:
  "index"  : integer 0, 1, 2, 3
  "title"  : string — a short 3-6 word title for this script angle
  "topic"  : string — the topic this script covers (from the topics bank)
  "script" : string — the full script text, paragraph style, ready to record
  "hook"   : string — just the opening sentence/hook (also included in script)
  "word_count" : integer — approximate word count of the script field
"""


def write_persona_scripts(
    skill_sheet_path: Path,
    num_options: int = 4,
) -> List[Dict[str, Any]]:
    """
    Read a persona skill sheet and generate num_options distinct script options.
    Returns a list of script objects.
    """
    skill_sheet = Path(skill_sheet_path).read_text(encoding="utf-8")

    user_msg = (
        f"Read this persona skill sheet fully. "
        f"Generate exactly {num_options} distinct scripts following the persona's structure, voice, and style. "
        f"Each script must cover a different topic from the topics bank. "
        f"Return ONLY the JSON array of {num_options} objects with keys: index, title, topic, script, hook, word_count.\n\n"
        f"SKILL SHEET:\n{skill_sheet}"
    )

    client = Groq(api_key=GROQ_KEY)
    raw = ""
    last_err = None
    # Try a few attempts: reasoning models can spend the whole token budget
    # thinking and return empty text, so keep reasoning low and retry.
    for attempt in range(3):
        kwargs = dict(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_msg},
            ],
            temperature=0.8,
            max_tokens=4200,
        )
        if "gpt-oss" in str(GROQ_MODEL):
            kwargs["reasoning_effort"] = "low"
        try:
            response = client.chat.completions.create(**kwargs)
        except TypeError:
            kwargs.pop("reasoning_effort", None)
            response = client.chat.completions.create(**kwargs)
        raw = (response.choices[0].message.content or "").strip()
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw).strip()
        i, j = raw.find("["), raw.rfind("]")
        if i != -1 and j > i:
            raw = raw[i:j + 1]
        try:
            json.loads(raw)
            break
        except Exception as exc:
            last_err = exc
            print(f"[persona_script_writer] attempt {attempt + 1} gave unusable output ({exc}); retrying", flush=True)
            raw = ""
    if not raw:
        raise ValueError(f"Script writer returned no usable JSON: {last_err}")

    scripts: List[Dict[str, Any]] = json.loads(raw)
    scripts = [s for s in scripts if isinstance(s, dict)]

    for i, s in enumerate(scripts):
        s["index"] = i
        s.setdefault("title", f"Script option {i + 1}")
        s.setdefault("topic", "")
        s.setdefault("hook", "")
        s.setdefault("word_count", len(s.get("script", "").split()))

    return scripts


if __name__ == "__main__":
    import sys
    sheet = sys.argv[1] if len(sys.argv) > 1 else "skill_sheet.txt"
    scripts = write_persona_scripts(Path(sheet))
    print(json.dumps(scripts, indent=2))
