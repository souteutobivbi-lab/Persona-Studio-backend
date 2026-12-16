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


def _parse_scripts(raw: str):
    """Turn model text into a list of script dicts. Tolerates fences, prose, bad newlines and truncation."""
    raw = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.DOTALL).strip()
    raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw).strip()
    # 1) whole text, or the outermost object / array
    candidates = [raw]
    for o, c in (("{", "}"), ("[", "]")):
        i, j = raw.find(o), raw.rfind(c)
        if i != -1 and j > i:
            candidates.append(raw[i:j + 1])
    for cand in candidates:
        try:
            data = json.loads(cand, strict=False)
        except Exception:
            continue
        if isinstance(data, dict):
            for key in ("scripts", "options", "results"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if isinstance(data, list) and any(isinstance(x, dict) and x.get("script") for x in data):
            return [x for x in data if isinstance(x, dict) and x.get("script")]
    # 2) salvage whatever complete script strings exist (handles truncated output)
    found = []
    for m in re.finditer(r'"script"\s*:\s*"((?:[^"\\]|\\.)*)"', raw, flags=re.DOTALL):
        try:
            text = json.loads('"' + m.group(1).replace("\n", "\\n") + '"')
        except Exception:
            text = m.group(1)
        if len(text.split()) >= 30:
            found.append({"script": text.strip()})
    return found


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
        f"Return ONLY a JSON object of the form {{\"scripts\": [ ... ]}} holding {num_options} objects with keys: index, title, topic, script, hook, word_count, sources (a list of full reference strings, only from the skill sheet's REFERENCES list; empty list if none). "
        f"Inside every text value use single quotes or none, never double quotes, and no line breaks.\n\n"
        f"SKILL SHEET:\n{skill_sheet}"
    )

    client = Groq(api_key=GROQ_KEY)
    raw = ""
    last_err = None
    # Models tried in order. Reasoning models can burn the token budget thinking
    # and return empty text, so a non-reasoning model is the fallback.
    models = [GROQ_MODEL, "llama-3.3-70b-versatile", "openai/gpt-oss-20b"]
    for model in models:
        use_json = True
        for attempt in range(2):
            kwargs = dict(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": user_msg},
                ],
                temperature=0.8,
                max_tokens=3000,
            )
            if "gpt-oss" in model:
                kwargs["extra_body"] = {"reasoning_effort": "low"}   # extra_body works on older groq SDKs too
            if use_json:
                kwargs["response_format"] = {"type": "json_object"}
            try:
                response = client.chat.completions.create(**kwargs)
            except Exception as exc:
                last_err = exc
                print(f"[persona_script_writer] {model} attempt {attempt + 1} API error: {str(exc)[:300]}", flush=True)
                if use_json and "response_format" in str(exc).lower():
                    use_json = False
                    continue  # JSON mode refused: retry this model without it
                break  # try the next model
            choice = response.choices[0]
            raw = (choice.message.content or "").strip()
            print(f"[persona_script_writer] {model} attempt {attempt + 1} finish={choice.finish_reason} chars={len(raw)}", flush=True)
            parsed = _parse_scripts(raw)
            if len(parsed) >= 2:
                raw = json.dumps(parsed)
                break
            last_err = ValueError(f"unusable output starting: {raw[:160]!r}")
            print(f"[persona_script_writer] {model} attempt {attempt + 1} unusable: {raw[:200]!r}", flush=True)
            raw = ""
        if raw:
            break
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
        if not isinstance(s.get("sources"), list):
            s["sources"] = [str(s["sources"])] if s.get("sources") else []

    return scripts


if __name__ == "__main__":
    import sys
    sheet = sys.argv[1] if len(sys.argv) > 1 else "skill_sheet.txt"
    scripts = write_persona_scripts(Path(sheet))
    print(json.dumps(scripts, indent=2))
