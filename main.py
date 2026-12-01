import asyncio, os, random, subprocess, uuid, json
from pathlib import Path
from fastapi import FastAPI, Form, UploadFile, File, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
import httpx
from supabase import create_client

app = FastAPI()

# In-memory skill file cache: persona_name -> full skill text
_skill_cache: dict = {}
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

GROQ_KEY       = os.environ.get("GROQ_KEY", "")
ELEVENLABS_KEY = os.environ.get("ELEVENLABS_KEY", "")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
sb = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None
FAL_KEY        = os.environ.get("FAL_KEY", "")
PEXELS_KEY     = os.environ.get("PEXELS_KEY", "")

UPLOAD_DIR = Path("/app/uploads")
OUTPUT_DIR = Path("/app/outputs")
JOBS_FILE  = Path("/app/jobs.json")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)





import threading
def _prewarm():
    try:
        from rembg import remove
        from PIL import Image
        import numpy as np
        print("Pre-warming rembg (bria model)...")
        remove(Image.fromarray(np.zeros((10,10,3), dtype=np.uint8)))
        print("rembg ready.")
    except Exception as e:
        print(f"rembg pre-warm error: {e}")
threading.Thread(target=_prewarm, daemon=True).start()

def load_jobs():
    try:
        if JOBS_FILE.exists():
            return json.loads(JOBS_FILE.read_text())
    except: pass
    return {}

def save_jobs(jobs):
    try: JOBS_FILE.write_text(json.dumps(jobs))
    except: pass

def get_job(jid):
    return load_jobs().get(jid, {"status": "not_found"})

def set_job(jid, data):
    jobs = load_jobs()
    jobs[jid] = data
    save_jobs(jobs)


@app.get("/robots.txt")
async def robots():
    return HTMLResponse("User-agent: *\nDisallow: /\n", media_type="text/plain")

@app.get("/health")
async def health():
    return {"status": "ok", "version": "3.0", "host": "railway"}

@app.get("/")
async def root():
    return FileResponse("static/mediahouz-home.html")

@app.get("/app")
async def app_page():
    p = Path(__file__).parent / "static" / "index.html"
    return FileResponse(str(p))

from fastapi.staticfiles import StaticFiles
static_path = Path(__file__).parent / "static"
if static_path.exists():
    app.mount("/assets", StaticFiles(directory=str(static_path)), name="static")

MUSIC_DIR = Path(__file__).parent / "static" / "music"
MUSIC_TRACKS = {
    "village-hearth-harp":  {"file": "village-hearth-harp.mp3",  "label": "Village Hearth ? warm harp"},
    "warm-drone-ambience":  {"file": "warm-drone-ambience.mp3",   "label": "Warm Drone ? meditation ambience"},
}

@app.get("/music-tracks")
async def list_music_tracks():
    return {"tracks": [{"id": k, "label": v["label"]} for k, v in MUSIC_TRACKS.items()]}

@app.get("/studio")
async def serve_studio():
    return FileResponse("static/index.html")

@app.get("/app")
async def serve_app_legacy():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/studio", status_code=301)


@app.post("/parse-skill")
async def parse_skill(skill_text: str = Form(...), persona_name: str = Form("")):
    from groq import Groq
    if persona_name:
        _skill_cache[persona_name.lower()] = skill_text
    client = Groq(api_key=GROQ_KEY)
    response = client.chat.completions.create(
        model="qwen/qwen3.8-27b",
        messages=[{"role": "user", "content": f"""You are reading a persona skill file for an AI influencer platform.
Extract the following fields from the skill file text below and return them as a JSON object.

Skill file:
{skill_text[:3000]}

Extract these fields (leave empty string if not found,
            max_tokens=350
        )):
- name: persona's full name
- age: persona's age as a number string
- role: their role and niche (e.g. "Transformation Authority ?-  Wealth")
- niche: primary niche keyword (e.g. "wealth", "property", "interior design", "health", "relationships", "mindset", "luxury lifestyle")
- appearance: physical description for image generation
- catchphrase: their signature phrase
- anchors: signature fixed visual details (e.g. "pearl earrings, warm smile")
- voice_summary: 2-3 sentence summary of their voice and tone
- hook_examples: 3 example hooks as a JSON array of strings
- cta_examples: 3 example CTAs as a JSON array of strings

Return ONLY valid JSON, nothing else. No markdown, no backticks."""}],
        max_tokens=600, temperature=0.3
    )
    try:
        raw = response.choices[0].message.content.strip()
        raw = raw.replace('```json','').replace('```','').strip()
        parsed = json.loads(raw)
        return {"status": "ok", "data": parsed}
    except Exception as e:
        return JSONResponse({"error": "Parse failed: "+str(e), "raw": response.choices[0].message.content[:200]}, status_code=400)

@app.post("/generate-topics")
async def generate_topics(
    persona_name: str = Form(...),
    niche: str = Form(...),
    skill_context: str = Form(""),
    count: str = Form("8")
):
    from groq import Groq
    client = Groq(api_key=GROQ_KEY)
    skill_hint = skill_context[:600] if skill_context else ""
    prompt = f"""Generate 8 specific, emotionally resonant content topic ideas for {persona_name}, a creator in the {niche} niche.

{f'Persona context: {skill_hint}' if skill_hint else ''}

Rules:
- Each topic must be specific, not vague (e.g. "Why you go back to the person who hurt you" NOT "relationships")
- Tap into something the audience is quietly struggling with right now
- 6-14 words each, conversational phrasing, no hashtags
- Make all 8 feel completely different from each other

Return ONLY a JSON array of 8 topic strings. No explanation, no numbering.
["Topic one", "Topic two", ...]"""
    response = client.chat.completions.create(
        model="qwen/qwen3.8-27b",
        messages=[{"role": "system", "content": "ABSOLUTE RULE: Never begin any script with the phrase A man who or A woman who. Always write in first person (I, my, we, as the persona. Never describe a third-person character."}, {"role": "user", "content": prompt}],
        max_tokens=350, temperature=0.97
    )
    raw = response.choices[0].message.content.strip()
    try:
        import re as _re
        raw = _re.sub(r'<think>.*?</think>', '', raw, flags=_re.DOTALL).strip()
        raw = raw.replace('```json','').replace('```','').strip()
        s = raw.find('['); e = raw.rfind(']')
        if s != -1 and e != -1: raw = raw[s:e+1]
        topics = json.loads(raw)
        if not isinstance(topics, list): topics = []
    except:
        topics = []
    return {"topics": topics}

@app.get("/voices")
async def get_voices():
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get("https://api.elevenlabs.io/v1/voices",
            headers={"xi-api-key": ELEVENLABS_KEY})
    if r.status_code != 200:
        return JSONResponse({"error": "ElevenLabs error"}, status_code=400)
    voices = r.json().get("voices", [])
    custom_voice = {"id": "mGzBE5uXRa6uy9ilKVOD", "name": "Soute - CEO", "description": "Custom cloned voice", "is_cloned": True}
    vlist = [{"id": v["voice_id"], "name": v["name"],
              "description": ", ".join(v.get("labels", {}).values()),
              "is_cloned": v.get("category") == "cloned"} for v in voices]
    if not any(v["id"] == "mGzBE5uXRa6uy9ilKVOD" for v in vlist):
        vlist.insert(0, custom_voice)
    return sorted(vlist, key=lambda x: (0 if x["is_cloned"] else 1))

@app.post("/generate-script")
async def generate_script(
    persona_name: str = Form(...),
    persona_age: str = Form(...),
    niche: str = Form(...),
    topic: str = Form(...),
    skill_context: Optional[str] = Form(None)
):
    from groq import Groq
    client = Groq(api_key=GROQ_KEY)

    # Detect Vivienne-style skill vs generic ? look for structure markers
    has_custom_script_structure = False
    has_ceo_structure = False
    _full_skill = _skill_cache.get((persona_name or "").lower(), "") or (skill_context or "")
    _ceo_topic_kws = ["nutlip","homivis","mediahouz","ceo","founder","launch","platform","investors","funding","startup","building","serial","proptech","yorkshire","second launch"]
    _ceo_skill_kws = ["nutlip","homivis","serial tech founder","building in public"]
    if niche.lower() in ["motivation","entrepreneurship"] or any(k in topic.lower() for k in _ceo_topic_kws) or any(k in (skill_context or "").lower() for k in _ceo_skill_kws):
        has_ceo_structure = True  # CEO/founder always uses CEO path

    sc_len = len(skill_context or "")
    sc_has = "SCRIPT STRUCTURE" in (skill_context or "")
    print(f"DEBUG flags: has_ceo={has_ceo_structure} has_custom={has_custom_script_structure} niche={niche!r} sc_len={sc_len} sc_has_struct={sc_has}")
    structure_rules = ""
    script_examples = ""
    signoffs = ""
    if (skill_context or _full_skill) and not has_ceo_structure:
        sc = skill_context or _full_skill
        has_custom_script_structure = ("SCRIPT STRUCTURE" in sc or "podcast confession" in sc.lower()
                                   or "EXAMPLE SCRIPTS" in sc or "The Claim" in sc)
        print(f"DEBUG2: has_custom={has_custom_script_structure} struct_in_sc={'SCRIPT STRUCTURE' in sc} sc_len={len(sc)}")

        def extract_section(text, heading):
            """Extract content between a heading and the next heading/separator."""
            idx = text.find(heading)
            if idx == -1:
                return ""
            rest = text[idx + len(heading):]
            # Find next section heading (ALL CAPS word followed by newline, or separator line)
            import re as _re
            m = _re.search(r'\n(?=[A-Z][A-Z ]{3,}\n|[=\-]{4,})', rest)
            end = m.start() if m else len(rest)
            return rest[:end].strip()

        if "SCRIPT STRUCTURE" in sc:
            structure_rules = extract_section(sc, "SCRIPT STRUCTURE")
        if "EXAMPLE SCRIPTS" in sc:
            script_examples = extract_section(sc, "EXAMPLE SCRIPTS")[:2000]
        if "SIGN-OFFS" in sc:
            signoffs = extract_section(sc, "SIGN-OFFS")


    # Universal prompt builder - skill sheet drives everything
    skill_block = ""
    if skill_context:
        skill_block = (
            "\n\n" + chr(9473)*39 + "\n"
            "PERSONA SKILL SHEET - READ AND FOLLOW:\n" +
            chr(9473)*39 + "\n" +
            (skill_context[:4000]) + "\n" +
            chr(9473)*39 + "\n"
            "The skill sheet above defines this persona's voice, structure, tone, and examples.\n"
            "Follow it exactly. It overrides any generic defaults below."
        )

    ceo_note = ""
    if has_ceo_structure:
        ceo_note = (
            "\nPERSONA TYPE: Serial tech founder / CEO. Always write in first person (I, my, we).\n"
            "NEVER describe this person from the outside. NEVER open with A man who or A woman who.\n"
        )

    niche_note = ""
    _niche_lower = niche.lower()
    if any(k in _niche_lower for k in ["motivation", "mindset", "purpose", "resilience", "growth", "discipline", "strength"]) and not any(k in _niche_lower for k in ["relationship", "love", "dating", "self-worth", "healing", "grief"]):
        niche_note = """
NICHE: Motivation / Mindset / Personal Growth

WRITING MANDATE - this overrides all generic defaults:
- Write DIRECTLY TO THE VIEWER about THEIR blocks, THEIR fears, THEIR potential right now
- NEVER narrate the persona's journey - this is entirely about the VIEWER
- The hook must call out a specific self-sabotaging thought the viewer recognises in themselves
- The middle must flip their understanding of something they thought was a weakness or failure
- The reward must give them one clear, quiet, powerful truth they can act on today
- FORBIDDEN: "I used to", "I learned", "my journey", hustle culture, toxic positivity, vague inspiration
- TONE: like the best version of themselves is speaking directly to them
- LENGTH: 55-65 words MAXIMUM. 20-second video. Every word must earn its place.
- Examples of good hooks:
  "You are not lazy. You are overwhelmed and you have been calling it failure."
  "The reason you keep starting over is not weakness. It is because you keep raising your own bar."
  "You did not give up. You protected yourself from something that was never going to give you what you needed."
- Each script must end with ONE sentence the viewer will save or send to someone who needs it
"""
    elif any(k in _niche_lower for k in ["relationship", "love", "dating", "connection", "self-worth", "healing", "grief"]):
        niche_note = """
NICHE: Relationships / Emotional Wellbeing / Self-Worth

WRITING MANDATE - this overrides all generic defaults:
- Write DIRECTLY TO THE VIEWER about THEIR life, THEIR feelings, THEIR situation - not the persona's story
- NEVER use "I used to", "I spent years", "I remember" - no personal anecdotes from the persona
- The hook must describe a specific feeling the viewer recognises INSTANTLY in themselves
- The middle must name the exact truth behind why they do what they do - the thing they have never articulated
- The reward must be one sentence that gives them relief, clarity, or permission
- FORBIDDEN: persona personal stories, CEO metaphors, business language, "redeploy", "asset", "capital"
- TONE: like the most honest voice in the viewer's own head finally speaking out loud
- LENGTH: 55-65 words MAXIMUM. 20-second video. Every word must earn its place.
- Examples of good hooks:
  "You are not forgiving them because you are kind. You are forgiving them because silence terrifies you."
  "You do not miss them. You miss who you were when you still believed it could work."
  "You are not too much. You have just been around people who needed you to be less."
- Each script must end with ONE line the viewer will screenshot, save, or send to someone they love
"""

    # Skill sheet defines its own structure ï¿½ suppress generic niche override
    if has_custom_script_structure:
        niche_note = ""

    prompt = (
        f"You are writing 5 short-form video scripts for {persona_name}, aged {persona_age}, "
        f"in the {niche} niche.\nTopic: {topic}\n"
        + ceo_note + niche_note + skill_block +
        ("""

SKILL SHEET STRUCTURE OVERRIDES EVERYTHING. Follow the SCRIPT STRUCTURE and EXAMPLE SCRIPTS sections from the skill sheet exactly.
Write in FIRST PERSON only (I, my, me). Open with the persona's name as the skill sheet shows.
NO question hooks. Each of the 5 scripts covers a DIFFERENT angle of the topic.
100-140 words per script.

Return ONLY a JSON array of 5 objects:
[{"title": "Short searchable title", "script": "Full script text", "keywords": ["#tag1"]}]

""" if has_custom_script_structure else
        "\n\nUNIVERSAL RULES (apply to every script regardless of persona):\n\n"
        "1. HOOK - every script MUST open with a provocative question (first sentence only).\n"
        "   Do NOT answer the question in the next sentence or anywhere in the middle.\n"
        "   The answer is the REWARD at the very end. The whole script builds toward it.\n"
        "   e.g. Why do the people who give the most always end up with the least?\n"
        "   e.g. What do you do the morning after you realise you have been shrinking yourself for years?\n"
        "2. MIDDLE - deliver the real value. Specific, earned, no waffle. "
        "Follow the skill sheet structure if one is provided.\n\n"
        "3. REWARD - last 1-2 sentences: the payoff that makes the whole watch worthwhile. "
        "Then one earned sign-off that matches the persona voice.\n\n"
        "LENGTH: 55-65 words per script MAXIMUM. 20-second video. Paragraph style only.\n"
        "No lists, no hashtags, no emojis, no stage directions.\n"
        "Each of the 5 scripts must cover a DIFFERENT angle of the topic.\n\n"
        "QUESTION HOOK RULE: When you open with a question, do NOT answer it in the next sentence. "
        "Let it hang. The answer should be earned through the middle and only land in the REWARD at the end.\n"
        "REPETITION RULE: No phrase, sentence, or line may appear in more than ONE of the 5 scripts. "
        "If a line is a persona signature, use it in one script only. Every script must feel distinct.\n\n"
        'Return ONLY a JSON array of 5 objects:\n'
        '[{"title": "Short searchable title", "script": "Full script text", "keywords": ["#tag1"]}]'
    )
    )
    max_tok = 2500
    model = "qwen/qwen3.8-27b"

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tok, temperature=0.88
    )
    raw = response.choices[0].message.content.strip()
    import re as _re
    # Strip <think>...</think> reasoning blocks
    raw = _re.sub(r'<think>.*?</think>', '', raw, flags=_re.DOTALL).strip()
    raw = raw.replace('```json','').replace('```','').strip()
    # Extract JSON array
    start = raw.find('[')
    end = raw.rfind(']')
    if start != -1 and end != -1:
        raw = raw[start:end+1]
    # Fix common model quirks: trailing commas before ] or }
    raw = _re.sub(r',\s*}', '}', raw)
    raw = _re.sub(r',\s*]', ']', raw)

    scripts = []
    all_keywords = []
    all_titles = []
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, list): parsed = [parsed]
        if parsed and isinstance(parsed[0], dict) and 'script' in parsed[0]:
            scripts = [item['script'] for item in parsed if isinstance(item, dict)]
            all_titles = [item.get('title', f'Script {j+1}') for j, item in enumerate(parsed) if isinstance(item, dict)]
            all_keywords = [item.get('keywords', []) for item in parsed if isinstance(item, dict)]
        else:
            scripts = [str(item) for item in parsed]
            all_keywords = [[] for _ in scripts]
    except Exception as parse_err:
        # Last resort: pull out individual script strings with regex
        found = _re.findall(r'"script"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)
        kw_found = _re.findall(r'"keywords"\s*:\s*\[([^\]]*)\]', raw)
        if found:
            scripts = [s.replace('\\"','"').replace('\\n','\n') for s in found]
            all_keywords = []
            for kblock in kw_found:
                kws = _re.findall(r'"([^"]+)"', kblock)
                all_keywords.append(kws)
            while len(all_keywords) < len(scripts):
                all_keywords.append([])
        else:
            scripts = []
            all_keywords = []

    # Filter out any malformed/too-short items
    valid = [(s, k, t) for s, k, t in zip(scripts, all_keywords, all_titles) if s and len(s.split()) >= 40]
    if valid:
        scripts, all_keywords, all_titles = zip(*valid)
        scripts, all_keywords, all_titles = list(scripts), list(all_keywords), list(all_titles)
    if not 'all_titles' in dir():
        all_titles = [f'Script {j+1}' for j in range(len(scripts))]
    elif not scripts:
        scripts = ["Script generation failed ? please try again."]
        all_keywords = [[]]

    return {
        "titles": all_titles if "all_titles" in dir() else [f"Script {j+1}" for j in range(len(scripts))],
        "scripts": scripts,
        "keywords": all_keywords,
        "script": scripts[0] if scripts else "",
        "words": len(scripts[0].split()) if scripts else 0
    }


@app.post("/clone-voice")
async def clone_voice(
    audio: UploadFile = File(...),
    name: str = Form("Cloned Voice"),
    persona_name: str = Form("")
):
    audio_bytes = await audio.read()
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            "https://api.elevenlabs.io/v1/voices/add",
            headers={"xi-api-key": ELEVENLABS_KEY},
            data={"name": name, "description": f"Cloned voice for {persona_name or name}"},
            files={"files": (audio.filename, audio_bytes, audio.content_type or "audio/mpeg")}
        )
    if r.status_code != 200:
        return JSONResponse({"error": f"ElevenLabs error: {r.text[:200]}"}, status_code=400)
    voice_id = r.json().get("voice_id")
    if not voice_id:
        return JSONResponse({"error": "No voice_id returned"}, status_code=400)
    return {"voice_id": voice_id, "name": name, "status": "cloned"}

@app.post("/generate-voice")
async def generate_voice(
    script: str = Form(...),
    voice_id: str = Form("EXAVITQu4vr4xnSDxMaL"),
    job_id: str = Form(None),

):
    jid = job_id or str(uuid.uuid4())[:8]
    out_path = OUTPUT_DIR / f"{jid}_voice.mp3"
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            headers={"xi-api-key": ELEVENLABS_KEY, "Content-Type": "application/json"},
            json={"text": script, "model_id": "eleven_multilingual_v2",
                  "voice_settings": {"stability": 0.38, "similarity_boost": 0.90, "style": 0.60, "use_speaker_boost": True}}
        )
    if r.status_code != 200:
        return JSONResponse({"error": r.text[:200]}, status_code=400)

    out_path.write_bytes(r.content)

    _crowd = Path(__file__).parent / "crowd_ambience.mp3"
    if _crowd.exists():
        import subprocess, shutil as _shutil
        _tmp = out_path.with_name(out_path.stem + "_mixed.mp3")
        try:
            subprocess.run(
                ["ffmpeg", "-y",
                 "-i", str(out_path),
                 "-stream_loop", "-1", "-i", str(_crowd),
                 "-filter_complex",
                 "[1:a]volume=0.04[ambient];"
                 "[1:a]volume=0.04,afade=t=in:st=0:d=2,afade=t=out:st=0:d=2[swell];"
                 "[ambient][swell]amix=inputs=2:duration=longest[crowd];"
                 "[0:a]volume=1.0[voice];"
                 "[voice][crowd]amix=inputs=2:duration=first:dropout_transition=2[out]",
                 "-map", "[out]",
                 "-codec:a", "libmp3lame", "-q:a", "4",
                 str(_tmp)],
                check=True, capture_output=True)
            _shutil.move(str(_tmp), str(out_path))
        except Exception:
            if _tmp.exists():
                _tmp.unlink(missing_ok=True)


    return {"job_id": jid, "audio_path": str(out_path), "status": "done"}

@app.get("/audio/{job_id}")
async def serve_audio(job_id: str):
    path = OUTPUT_DIR / f"{job_id}_voice.mp3"
    if path.exists():
        return FileResponse(str(path), media_type="audio/mpeg")
    return JSONResponse({"error": "not found"}, status_code=404)

def build_portrait_prompt(appearance: str, persona_age: str, outfit: str, outfit_color: str = "", sex: str = "female", skill_context: str = "", pose: str = "side") -> str:
    """Build podcast-style seated portrait prompt matching linakodi1_ / mayaa_speaks aesthetic.

    The appearance string from the persona is layered ON TOP of a hardcoded base that locks
    the podcast format, skin, body type and setting. This ensures the aesthetic never drifts
    regardless of what text is in the persona skill file.
    """
    color_hint = f"{outfit_color} " if outfit_color else ""

    # Derive gender word and sex flag
    _is_male = sex.lower() in ("male", "m", "man")
    gender_word = "man" if _is_male else "woman"

    # Base identity layer ? branches by sex
    if _is_male:
        base_identity = (
            "deep rich warm dark brown skin, sharp angular jawline, high cheekbones, "
            "dark brown eyes, close-cropped or short natural hair, "
            "West African facial bone structure, "
            "broad shoulders, lean athletic build, strong upright posture, "
            "clean well-groomed appearance, confident composed expression"
        )
    else:
        base_identity = (
            "deep rich warm amber-brown luminous skin, high-gloss healthy glow on cheekbones and shoulders, "
            "high cheekbones, almond-shaped dark brown eyes, long flared black lashes, "
            "full wide lips with nude-brown gloss, strong defined jawline, broad smooth forehead, "
            "West African facial bone structure, "
            "full-figured curvy body, full rounded bust, soft voluminous arms, thick legs crossed, "
            "hourglass silhouette with natural weight and softness, substantial physical presence, "
            "long voluminous natural black curls falling past shoulders, "
            "natural glam makeup, contoured cheeks, highlighted nose bridge, defined arched brows, "
            "gold medium hoop earrings, thin gold chain necklace, gold wrist bracelet"
        )

    # Persona-specific overrides (age, any unique traits from skill file)
    persona_layer = appearance if appearance else ""

    # Parse PORTRAIT SCENE from skill file ? handles both "PORTRAIT SCENE: x" and section header format
    custom_scene = ""
    if skill_context and "PORTRAIT SCENE" in skill_context:
        idx = skill_context.find("PORTRAIT SCENE")
        rest = skill_context[idx + len("PORTRAIT SCENE"):]
        for _line in rest.splitlines():
            _line = _line.strip()
            # Skip the colon-only line, dividers, and blank lines
            if not _line or _line == ":" or all(c in "?---=" for c in _line):
                continue
            # If inline (PORTRAIT SCENE: content), strip leading colon
            custom_scene = _line.lstrip(":").strip()
            break

    # Podcast set ? front pose always faces camera; custom_scene only used for side
    if pose == 'front':
        podcast_set = (
            'seated facing directly into camera, body square to lens, '
            'eyes making direct intense eye contact with the camera lens, '
            'looking straight into camera with confident composed expression, '
            'NOT looking to the side NOT looking away, '
            'tight medium shot head to mid-chest, professional studio lighting'
        )
    elif sex.lower() in ('male', 'm', 'man'):
        podcast_set = (
            'STRICT POSE REQUIREMENT: body turned 45 degrees away from camera, three-quarter side profile, '
            'torso and shoulders angled toward left edge of frame, NOT facing camera directly, '
            'head turned sideways ? eyes looking off to the side NOT into the lens, '
            'seated side-on in a dark leather podcast chair, leaning slightly forward, '
            'large black condenser podcast microphone on boom arm to one side, '
            'warm amber and gold studio lighting, moody low-key professional broadcast setup, '
            'dark charcoal or deep navy acoustic panel wall, subtle warm backlight creating depth, '
            'tight medium shot head to mid-chest, subject in three-quarter profile not looking at camera, '
            'CEO thought-leader energy, no plants, no cream furniture, no bright white backgrounds'
        )
    else:
        podcast_set = (
            'STRICT POSE REQUIREMENT: body turned 45 degrees away from camera, three-quarter side profile, '
            'torso and shoulders angled toward left edge of frame, body NOT square to camera, '
            'seated in podcast studio chair, legs crossed, relaxed conversational posture, '
            'HEAD TURNED TOWARD CAMERA: face rotated back to look directly into the lens, '
            'direct eye contact with camera, eyes looking straight into the lens, '
            'hands resting naturally in lap, upper body and arms fully visible in frame, '
            'large black podcast microphone on boom arm positioned in front slightly to right, '
            'background: soft warm grey textured wall, '
            'large lush tropical areca palm plant with long green fronds behind right shoulder, '
            'bright professional studio lighting, key light and fill light setup, '
            'soft diffused light on face and shoulders, warm amber tones, '
            'high-key studio portrait lighting, shallow depth of field, bokeh background, '
            'camera angle at chest level, tight medium shot framing head to mid-torso'
        )
    photo_tech = (
        "Sony A7R IV 85mm f1.4 portrait lens, "
        "natural skin texture visible pores real human skin, "
        "photorealistic authentic photography not airbrushed not CGI, "
        "sharp crisp face soft blurred background, "
        "outfit colour is exact and pure with no colour bleed from other sources, "
        "professional editorial portrait photography, high resolution"
    )

    _override_keywords = (
        "white british", "white woman", "white man", "white female", "white male",
        "tanned", "brunette", "blonde", "fair skin", "pale skin", "olive skin",
        "caucasian", "european", "light skin", "medium skin",
    )
    _app_lower = appearance.lower() if appearance else ""
    if appearance and any(kw in _app_lower for kw in _override_keywords):
        base_identity = appearance
        persona_layer = ""

    _scene_keywords = ("kitchen", "seated at", "background:", "island", "worktop", "counter", "standing in")
    _identity_has_scene = appearance and any(kw in _app_lower for kw in _scene_keywords)

    if _identity_has_scene:
        scene = base_identity
    elif custom_scene:
        scene = custom_scene
    else:
        scene = podcast_set

    return (
        f"photorealistic portrait photograph, {persona_age} year old {gender_word}, "
        f"{base_identity}, "
        f"{persona_layer}, "
        f"wearing a {color_hint}{outfit}, well-fitted, sharp and professional, "
        f"{scene}, "
        f"{photo_tech}"
    )

def get_face_similarity(img_path_a: str, img_path_b: str) -> float:
    """Compare two face images using insightface buffalo_l. Returns cosine similarity 0.0?1.0.
    Used only as a post-generation quality check ? never as a retry trigger for generation."""
    try:
        import insightface
        import numpy as np
        from PIL import Image
        _app = insightface.app.FaceAnalysis(
            name="buffalo_l",
            root=os.environ.get("INSIGHTFACE_HOME", "/app/insightface_models"),
            providers=["CPUExecutionProvider"]
        )
        _app.prepare(ctx_id=0, det_size=(640, 640))
        def _emb(path):
            img_np = np.array(Image.open(path).convert("RGB"))
            faces = _app.get(img_np)
            if not faces:
                return None
            return sorted(faces, key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]), reverse=True)[0].normed_embedding
        ea, eb = _emb(img_path_a), _emb(img_path_b)
        if ea is None or eb is None:
            return -1.0  # -1 signals "no face detected" to caller
        sim = float(np.dot(ea, eb))
        print(f"Face similarity: {sim:.3f}")
        return sim
    except Exception as e:
        print(f"Face similarity error (skipping): {e}")
        return -1.0

# Persistent master portrait store ? survives Railway restarts
# Saved to /app/master_portraits.json; fal CDN URLs are permanent
PORTRAITS_FILE = Path("/app/master_portraits.json")
LORAS_FILE = Path("/app/loras.json")

def load_lora_registry() -> dict:
    try:
        if LORAS_FILE.exists():
            return json.loads(LORAS_FILE.read_text())
    except Exception as e:
        print(f"Warning: could not load lora registry: {e}")
    return {}

def save_lora_registry(registry: dict):
    try:
        LORAS_FILE.write_text(json.dumps(registry, indent=2))
    except Exception as e:
        print(f"Warning: could not save lora registry to disk: {e}")
    if sb:
        try:
            for name, data in registry.items():
                url = data.get("fal_url") or data.get("url", "") if isinstance(data, dict) else str(data)
                trigger = data.get("trigger_word", name.lower()) if isinstance(data, dict) else name.lower()
                sb.table("loras").upsert(
                    {"persona_name": name, "lora_url": url, "trigger_word": trigger},
                    on_conflict="persona_name"
                ).execute()
            print(f"Saved {len(registry)} LoRAs to Supabase")
        except Exception as e:
            print(f"Supabase lora save error: {e}")

LORA_REGISTRY: dict = load_lora_registry()

# Hardcoded permanent LoRA URLs - updated at runtime when new LoRAs are trained
HARDCODED_LORAS = {
    "Vivienne": "https://v3b.fal.media/files/b/0aadab06/QU27nj5UoW1NIJ40q_O9S_vivienne_v1.safetensors",
}

def load_master_portraits() -> dict:
    if sb:
        try:
            rows = sb.table("portraits").select("*").execute().data
            if rows:
                result = {r["persona_name"]: {"url": r["portrait_url"]} for r in rows}
                print(f"Loaded {len(result)} portraits from Supabase: {list(result.keys())}")
                return result
        except Exception as e:
            print("Supabase portrait load error:", e)
    try:
        if PORTRAITS_FILE.exists():
            data = json.loads(PORTRAITS_FILE.read_text())
            print(f"Loaded {len(data)} locked portraits from disk: {list(data.keys())}")
            return data
    except Exception as e:
        print(f"Warning: could not load master portraits: {e}")
    return {}

def save_master_portraits(portraits: dict):
    try:
        PORTRAITS_FILE.write_text(json.dumps(portraits, indent=2))
    except Exception as e:
        print(f"Warning: could not save master portraits to disk: {e}")
    if sb:
        try:
            for name, data in portraits.items():
                url = data.get("url", "") if isinstance(data, dict) else str(data)
                sb.table("portraits").upsert(
                    {"persona_name": name, "portrait_url": url},
                    on_conflict="persona_name"
                ).execute()
            print(f"Saved {len(portraits)} portraits to Supabase")
        except Exception as e:
            print(f"Supabase portrait save error: {e}")

MASTER_PORTRAITS: dict = load_master_portraits()  # persona_id ? {"local": path, "url": fal_url}

@app.post("/set-master-portrait")
async def set_master_portrait(
    persona_id: str = Form(...),
    portrait: UploadFile = File(...)
):
    """Upload the locked master portrait for a persona.
    Stored locally AND uploaded to fal CDN for persistence across restarts.
    All future PuLID generations use this face as the identity reference."""
    import fal_client
    os.environ["FAL_KEY"] = FAL_KEY
    master_path = OUTPUT_DIR / f"master_{persona_id}.png"
    master_path.write_bytes(await portrait.read())
    # Upload to fal CDN for persistence
    fal_url = fal_client.upload_file(str(master_path))
    MASTER_PORTRAITS[persona_id] = {"local": str(master_path), "url": fal_url}
    save_master_portraits(MASTER_PORTRAITS)
    print(f"[LOCKED] Master portrait saved for '{persona_id}': {fal_url}")
    return {"status": "ok", "persona_id": persona_id, "fal_url": fal_url}

@app.post("/get-master-portrait")
async def get_master_portrait(persona_id: str = Form(...)):
    """Return the stored master portrait URL for a persona."""
    entry = MASTER_PORTRAITS.get(persona_id)
    if not entry:
        return JSONResponse({"error": "No master portrait set for this persona"}, status_code=404)
    return {"persona_id": persona_id, "fal_url": entry["url"], "has_master": True}

@app.get("/locked-personas")
async def list_locked_personas():
    """Return all personas that have a locked master portrait."""
    return {
        "locked": [
            {"persona_id": pid, "fal_url": entry["url"]}
            for pid, entry in MASTER_PORTRAITS.items()
        ],
        "count": len(MASTER_PORTRAITS)
    }

@app.delete("/locked-personas/{persona_id}")
async def delete_locked_persona(persona_id: str):
    """Remove identity lock for a persona."""
    if persona_id not in MASTER_PORTRAITS:
        return JSONResponse({"error": "Not found"}, status_code=404)
    del MASTER_PORTRAITS[persona_id]
    save_master_portraits(MASTER_PORTRAITS)
    print(f"[UNLOCKED] Removed identity lock for '{persona_id}'")
    return {"status": "ok", "persona_id": persona_id}

@app.post("/generate-portrait")
async def generate_portrait(
    persona_name: str = Form(...),
    persona_age: str = Form(...),
    appearance: str = Form(...),
    outfit: str = Form("elegant fitted dress"),
    outfit_color: str = Form(""),
    count: int = Form(1),
    persona_id: str = Form(""),
    master_url: str = Form(""),
    pose: str = Form("side"),
    sex: str = Form("female"),
    skill_context: str = Form("")
):
    """Generate podcast-style portrait.
    Returns {job_id, status:"running"} immediately.
    Poll /portrait-status/{jid} until status=="complete".
    """
    import fal_client
    os.environ["FAL_KEY"] = FAL_KEY
    jid = str(uuid.uuid4())[:8]

    # Resolve master portrait URL ? must be a public https URL for fal
    ref_url = master_url.strip()
    if ref_url and not ref_url.startswith("http"):
        ref_url = ""
    if not ref_url and persona_id:
        entry = MASTER_PORTRAITS.get(persona_id)
        if entry:
            ref_url = entry["url"]
    if not ref_url and persona_id:
        for key, entry in MASTER_PORTRAITS.items():
            if key.lower() == persona_id.lower():
                ref_url = entry["url"]
                break

    prompt = build_portrait_prompt(appearance, persona_age, outfit, outfit_color, sex=sex, skill_context=skill_context, pose=pose)
    set_job(jid, {"status": "running", "progress": 0, "stage": "generating"})

    def _run():
        try:
            import fal_client as _fal
            import requests as _req
            _imgs   = []
            _scores = []
            _method = "flux"
            n = min(count, 4)

            for i in range(n):
                img_path = OUTPUT_DIR / f"{jid}_portrait_{i}.png"
                set_job(jid, {
                    "status": "running",
                    "stage": f"generating_{i+1}_of_{n}",
                    "progress": int((i / n) * 80)
                })

                if ref_url:
                    print(f"[{jid}] PuLID {i} master: {ref_url[:60]}...")
                    # fal-ai/pulid is the proven face-lock model (instant-character stalls)
                    try:
                        result = _fal.subscribe("fal-ai/pulid", arguments={
                            "prompt": prompt,
                            "face_image_url": ref_url,
                            "num_inference_steps": 20,
                            "style_strength": 20,
                            "num_images": 1,
                        })
                        imgs = result.get("images") or result.get("image") or []
                        if isinstance(imgs, dict):
                            imgs = [imgs]
                        img_url = imgs[0]["url"]
                        _method = "pulid"
                        print(f"[{jid}] PuLID {i} done: {img_url[:60]}")
                    except Exception as pulid_err:
                        print(f"[{jid}] PuLID failed ({pulid_err!r}), falling back to FLUX Dev")
                        result = _fal.subscribe("fal-ai/flux/dev", arguments={
                            "prompt": prompt,
                            "image_size": "portrait_4_3",
                            "num_inference_steps": 28,
                            "guidance_scale": 3.5,
                            "num_images": 1,
                            "enable_safety_checker": False
                        })
                        img_url = result["images"][0]["url"]
                        _method = "flux-fallback"
                else:
                    print(f"[{jid}] FLUX Dev {i} (no master)")
                    result = _fal.subscribe("fal-ai/flux/dev", arguments={
                        "prompt": prompt,
                        "image_size": "portrait_4_3",
                        "num_inference_steps": 28,
                        "guidance_scale": 3.5,
                        "num_images": 1,
                        "enable_safety_checker": False
                    })
                    img_url = result["images"][0]["url"]
                    _method = "flux"

                r = _req.get(img_url, timeout=60)
                img_path.write_bytes(r.content)

                score = -1.0
                if ref_url:
                    master_local = MASTER_PORTRAITS.get(persona_id, {}).get("local")
                    if master_local and Path(master_local).exists():
                        score = get_face_similarity(str(img_path), master_local)

                _imgs.append(f"/portrait/{jid}/{i}")
                _scores.append(round(score, 3) if score >= 0 else None)

            set_job(jid, {
                "status":           "complete",
                "progress":         100,
                "stage":            "done",
                "images":           _imgs,
                "identity_scores":  _scores,
                "method":           _method,
                "master_used":      bool(ref_url)
            })
            print(f"[{jid}] Portrait generation complete ({_method})")

        except Exception as e:
            import traceback; traceback.print_exc()
            set_job(jid, {"status": "error", "error": str(e), "progress": 0})

    threading.Thread(target=_run, daemon=True).start()
    return {"job_id": jid, "status": "running"}


@app.get("/portrait-status/{jid}")
async def portrait_status(jid: str):
    return get_job(jid)


@app.get("/portrait/{jid}/{idx}")
async def serve_portrait(jid: str, idx: int):
    path = OUTPUT_DIR / f"{jid}_portrait_{idx}.png"
    if path.exists():
        return FileResponse(str(path), media_type="image/png")
    return JSONResponse({"error": "not found"}, status_code=404)

PODCAST_SCENE_PROMPT = (
    "empty podcast studio interior, no people, warm grey neutral wall, "
    "large lush tropical areca palm plant with long green fronds in background, "
    "beige or cream upholstered podcast chair visible, "
    "black microphone on boom arm stand, warm amber studio lighting, "
    "soft bokeh background, cinematic shallow depth of field, "
    "professional photography, sharp foreground soft background, "
    "warm cozy atmosphere, photorealistic"
)

@app.post("/generate-scene")
async def generate_scene(
    scene_description: str = Form(...),
    width: int = Form(512),
    height: int = Form(768),
    use_podcast_default: bool = Form(False)
):
    import fal_client
    os.environ["FAL_KEY"] = FAL_KEY
    jid = str(uuid.uuid4())[:8]
    if use_podcast_default or scene_description.strip() == "":
        prompt = PODCAST_SCENE_PROMPT
    else:
        prompt = (f"{scene_description}, no people, no text, photorealistic, "
                  f"cinematic lighting, high quality interior photography, sharp focus")
    try:
        result = fal_client.subscribe("fal-ai/flux/schnell", arguments={
            "prompt": prompt,
            "image_size": "portrait_4_3" if height > width else "landscape_4_3",
            "num_inference_steps": 8, "num_images": 1,
            "enable_safety_checker": False
        })
        img_url = result["images"][0]["url"]
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(img_url)
        img_path = OUTPUT_DIR / f"{jid}_scene.png"
        img_path.write_bytes(r.content)
        return {"job_id": jid, "status": "complete", "image_url": f"/scene/{jid}"}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

@app.get("/scene/{jid}")
async def serve_scene(jid: str):
    path = OUTPUT_DIR / f"{jid}_scene.png"
    if path.exists():
        return FileResponse(str(path), media_type="image/png")
    return JSONResponse({"error": "not found"}, status_code=404)

@app.post("/generate-video")
async def generate_video(
    portrait: UploadFile = File(...),
    audio: UploadFile = File(...),
    scene: Optional[UploadFile] = File(None),
    job_id: str = Form(None),
    bg_music: str = Form(""),  # track id from MUSIC_TRACKS, empty = no music
    script: Optional[str] = Form(None),
    caption_style: Optional[str] = Form(None),
    preroll: bool = Form(False),
    scene_model: str = Form("minimax-h3-lite"),  # h3 lite, minimax-turbo, minimax-h3
    lora_url: str = Form(""),
    trigger_word: str = Form(""),
):
    jid = job_id or str(uuid.uuid4())[:8]
    set_job(jid, {"status": "running", "progress": 0, "stage": "starting"})
    portrait_path = UPLOAD_DIR / f"{jid}_portrait.png"
    portrait_path.write_bytes(await portrait.read())
    audio_path = UPLOAD_DIR / f"{jid}_audio.mp3"
    audio_path.write_bytes(await audio.read())
    scene_path = None
    if scene and scene.filename:
        scene_path = UPLOAD_DIR / f"{jid}_scene.png"
        scene_path.write_bytes(await scene.read())
    music_path = None
    if bg_music and bg_music in MUSIC_TRACKS:
        music_path = str(MUSIC_DIR / MUSIC_TRACKS[bg_music]["file"])
        print(f"[{jid}] Background music: {bg_music}")
    asyncio.create_task(run_video_pipeline(jid, str(portrait_path), str(audio_path), scene_path, music_path, script_text=script, caption_style=caption_style, preroll=preroll, scene_model=scene_model, lora_url=lora_url, trigger_word=trigger_word))
    return {"job_id": jid, "status": "running"}

SCENE_MODEL_MAP = {
    "minimax-h3-lite":  "minimax/h3/image-to-video",
    "minimax-turbo":    "minimax/h3-max-turbo/image-to-video",
    "minimax-h3":       "minimax/h3-max/image-to-video",
}

async def run_video_pipeline(jid, portrait_path, audio_path, scene_path=None, music_path=None, script_text=None, caption_style=None, preroll=False, scene_model="minimax-h3-lite", lora_url="", trigger_word=""):
    try:
        import fal_client
        from PIL import Image
        from rembg import remove as rembg_remove
        os.environ["FAL_KEY"] = FAL_KEY
        print(f"[{jid}] Pipeline started.")

        # Stage 1: Remove background with rembg (bria model - best quality)
        set_job(jid, {"status": "running", "stage": "removing_background", "progress": 10})
        print(f"[{jid}] Removing background...")
        portrait_rgba = rembg_remove(Image.open(portrait_path))
        print(f"[{jid}] Background removed.")

        # Stage 2: Composite onto scene if provided
        if scene_path and Path(scene_path).exists():
            set_job(jid, {"status": "running", "stage": "compositing", "progress": 20})
            print(f"[{jid}] Compositing...")
            bg = Image.open(scene_path).convert("RGBA")
            bg = bg.resize(portrait_rgba.size, Image.LANCZOS)
            bg.paste(portrait_rgba, (0, 0), portrait_rgba)
            final_portrait_path = str(UPLOAD_DIR / f"{jid}_composite.png")
            bg.convert("RGB").save(final_portrait_path)
            print(f"[{jid}] Composite done.")
        else:
            final_portrait_path = portrait_path

        # Stage 3: Upload files
        set_job(jid, {"status": "running", "stage": "uploading", "progress": 30})
        print(f"[{jid}] Uploading...")
        portrait_url = fal_client.upload_file(final_portrait_path)
        audio_url = fal_client.upload_file(audio_path)
        print(f"[{jid}] Uploaded.")
        # Stage 4: Generate video with flashtalk (talking head with natural movement)
        set_job(jid, {"status": "running", "stage": "generating_video", "progress": 40})
        print(f"[{jid}] Starting flashtalk...")
        result = fal_client.subscribe(
            "fal-ai/flashtalk",
            arguments={"image_url": portrait_url, "audio_url": audio_url, "enhance_quality": True, "sync_mode": "high"}
        )
        print(f"[{jid}] Flashtalk done: duration={result.get('duration')}s")
        output_url = result.get("video", {}).get("url")
        if not output_url:
            raise Exception("No video URL from flashtalk: " + str(result))

        # Stage 5: Download
        set_job(jid, {"status": "running", "stage": "downloading", "progress": 80})
        raw_path = str(OUTPUT_DIR / f"{jid}_raw.mp4")
        import urllib.request as _ur2
        _ur2.urlretrieve(output_url, raw_path)
        print(f"[{jid}] Downloaded raw video.")
        # Stage 5b: Cinematic scene pre-roll derived from script
        if preroll and script_text:
            set_job(jid, {"status": "running", "stage": "generating_preroll", "progress": 83})
            print(f"[{jid}] Generating cinematic pre-roll from script...")
            try:
                from groq import Groq as _Groq
                _gc = _Groq(api_key=GROQ_KEY)
                _sr = _gc.chat.completions.create(
                    model="qwen/qwen3.8-27b",
                    messages=[{"role": "user", "content": (
                        "You are generating a cinematic opening shot for a short-form video by Vivienne, a 28-year-old British-Nigerian woman based in London who talks about relationships, self-worth and motivation.\n\n"
                        "Her world: warm London interiors, terracotta and cream tones, lush tropical plants, afternoon golden light, contemporary open-plan spaces with wooden floors and floor-to-ceiling windows, cream upholstered chairs, home offices with trailing plants and books.\n\n"
                        f"Script topic: {script_text[:200] if script_text else 'relationships and self-worth'}\n\n"
                        "Write ONE 4-second cinematic opening shot (12-18 words). "
                        "Set in Vivienne's warm London world ï¿½ arriving at a beautiful home, an entrance hall, a light-filled living room, or a lush interior. "
                        "Slow camera movement. Warm cinematic light. Vertical 9:16 frame. "
                        "Return ONLY the shot description, nothing else, no quotes."
                    )}],
                    max_tokens=50, temperature=0.7
                )
                _raw = (_sr.choices[0].message.content or "").strip().strip("\"'")
                print(f"[{jid}] Full Groq msg: {_sr.choices[0].message}")
                scene_prompt = _raw
                print(f"[{jid}] Raw Groq response: {repr(_raw)}")
                print(f"[{jid}] Pre-roll prompt: {scene_prompt}")
                # If LoRA available: generate character-consistent frame then animate
                first_frame_url = None
                if lora_url.strip():
                    _tw = trigger_word.strip() or "VIVIENNE"
                    _lora_to_use = lora_url.strip()
                    if _lora_to_use.startswith("/lora-file/"):
                        _slug = _lora_to_use.split("/lora-file/")[-1]
                        _reg = LORA_REGISTRY.get(_slug)
                        if _reg and _reg.get("fal_url"):
                            _lora_to_use = _reg["fal_url"]
                        elif HARDCODED_LORAS.get(_slug):
                            _lora_to_use = HARDCODED_LORAS[_slug]
                    _flux_prompt = (
                        f"{_tw}, 28-year-old British-Nigerian woman, deep warm amber-brown skin, "
                        "long voluminous natural black curls, full-figured curvy body, "
                        f"burnt orange bodycon midi dress, large gold hoop earrings, {scene_prompt}, "
                        "cinematic warm golden light, photorealistic, vertical 9:16"
                    )
                    print(f"[{jid}] Pre-roll LoRA frame: {_flux_prompt[:80]}...")
                    try:
                        _flux_res = fal_client.subscribe(
                            "fal-ai/flux-lora",
                            arguments={
                                "prompt": _flux_prompt,
                                "image_size": {"width": 720, "height": 1280},
                                "loras": [{"path": _lora_to_use, "scale": 0.85}],
                                "num_inference_steps": 28,
                                "guidance_scale": 3.5,
                            }
                        )
                        _imgs = _flux_res.get("images") or []
                        if _imgs:
                            first_frame_url = (_imgs[0].get("url") if isinstance(_imgs[0], dict) else _imgs[0])
                            print(f"[{jid}] Pre-roll frame ready: {str(first_frame_url)[:60]}")
                    except Exception as _fe:
                        print(f"[{jid}] LoRA frame failed (falling back to text-to-video): {_fe}")
                _scene_endpoint = SCENE_MODEL_MAP.get(scene_model, "minimax/h3/image-to-video")
                _minimax_args = {"prompt": scene_prompt, "duration": 4, "aspect_ratio": "9:16"}
                if first_frame_url:
                    _minimax_args["first_frame_image"] = first_frame_url
                print(f"[{jid}] Scene model: {scene_model} → {_scene_endpoint}")
                pr_result = fal_client.subscribe(
                    _scene_endpoint,
                    arguments=_minimax_args
                )
                pr_url = (pr_result.get("video") or {}).get("url") or pr_result.get("url")
                if pr_url:
                    pr_raw = str(OUTPUT_DIR / f"{jid}_preroll_raw.mp4")
                    import urllib.request as _ur3
                    _ur3.urlretrieve(pr_url, pr_raw)
                    pr_norm = str(OUTPUT_DIR / f"{jid}_preroll_norm.mp4")
                    subprocess.run([
                        "ffmpeg", "-y", "-i", pr_raw,
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                        "-shortest",
                        "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                               "pad=720:1280:(ow-iw)/2:(oh-ih)/2,fps=25,format=yuv420p",
                        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                        "-c:a", "aac", "-b:a", "128k", pr_norm
                    ], check=True)
                    raw_norm = str(OUTPUT_DIR / f"{jid}_raw_norm.mp4")
                    subprocess.run([
                        "ffmpeg", "-y", "-i", raw_path,
                        "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                               "pad=720:1280:(ow-iw)/2:(oh-ih)/2,fps=25,format=yuv420p",
                        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                        "-c:a", "aac", "-b:a", "128k", raw_norm
                    ], check=True)
                    concat_list = str(OUTPUT_DIR / f"{jid}_concat_list.txt")
                    concat_out  = str(OUTPUT_DIR / f"{jid}_preconcat.mp4")
                    with open(concat_list, "w") as _cl:
                        _cl.write(f"file '{pr_norm}'\nfile '{raw_norm}'\n")
                    subprocess.run([
                        "ffmpeg", "-y", "-i", pr_norm, "-i", raw_norm,
                        "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
                        "-map", "[v]", "-map", "[a]",
                        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                        "-c:a", "aac", "-b:a", "128k", concat_out
                    ], check=True)
                    raw_path = concat_out
                    print(f"[{jid}] Pre-roll prepended: {scene_prompt[:50]}")
            except Exception as _pre_err:
                print(f"[{jid}] Pre-roll skipped (non-fatal): {_pre_err}")

        # Stage 6: Fix aspect ratio + grain filter + optional background music
        set_job(jid, {"status": "running", "stage": "processing", "progress": 90})
        final_path = str(OUTPUT_DIR / f"{jid}_final.mp4")
        # Scale to true 9:16 (720x1280) ? flashtalk outputs landscape so we
        # scale to height 1280 then center-crop to 720 wide.
        # ?? Build video filters ?????????????????????????????????????????????
        # Vignette filter
        vignette = ",vignette=PI/4"

        # Opening zoom-in 1.0x -> 1.08x over first 1.5s (45 frames @ 25fps)
        zoom_filter = (
            "zoompan=z='if(lte(on,45),1.0+0.08*(on/45),1.08)'"
            ":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            ":d=1:s=720x1280,"
        )
        vf = (
            "scale=760:1352,"
            "crop=720:1280,"
            + zoom_filter +
            "noise=alls=8:allf=t+u,"
            "unsharp=5:5:1.2:5:5:0.0,"
            "eq=contrast=1.05:brightness=-0.02:saturation=0.92"
            + vignette
        )
        if music_path and Path(music_path).exists():
            print(f"[{jid}] Mixing background music: {music_path}")
            ret = subprocess.run([
                "ffmpeg",
                "-i", raw_path,
                "-stream_loop", "-1", "-i", music_path,
                "-vf", vf,
                "-filter_complex",
                "[1:a]volume=0.02,aloop=loop=-1:size=2147483647[bg];[0:a]volume=2.2[voice];[voice][bg]amix=inputs=2:duration=first:dropout_transition=2[a]",
                "-map", "0:v", "-map", "[a]",
                "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                final_path, "-y"
            ], capture_output=True)
        else:
            ret = subprocess.run([
                "ffmpeg", "-i", raw_path,
                "-vf", vf,
                "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                "-af", "volume=2.2", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                final_path, "-y"
            ], capture_output=True)
        print(f"[{jid}] ffmpeg done. Return code: {ret.returncode}")
        if ret.returncode != 0:
            print(f"[{jid}] ffmpeg stderr: {ret.stderr.decode()[:500]}")

        if not Path(final_path).exists():
            final_path = raw_path

        # Upload final video to fal.ai storage for permanent URL
        # Upload final video to fal.ai storage for permanent URL
        print(f"[{jid}] Uploading final video to fal.ai storage...")
        final_url = fal_client.upload_file(final_path)
        print(f"[{jid}] Final URL: {final_url}")

        set_job(jid, {"status": "complete", "progress": 100, "stage": "done", 
                      "output": final_path, "url": final_url})
        print(f"[{jid}] Pipeline complete!")

    except Exception as e:
        print(f"[{jid}] ERROR: {e}")
        import traceback
        traceback.print_exc()
        set_job(jid, {"status": "error", "error": str(e), "progress": 0})

@app.get("/video-status/{job_id}")
async def video_status(job_id: str):
    return get_job(job_id)

@app.get("/download/{job_id}")
async def download_video(job_id: str):
    job = get_job(job_id)
    if job.get("status") == "complete":
        # Redirect to permanent fal.ai URL
        url = job.get("url")
        if url:
            from fastapi.responses import RedirectResponse
            return RedirectResponse(url)
        # Fallback to local file if still available
        if job.get("output") and Path(job["output"]).exists():
            return FileResponse(job["output"], media_type="video/mp4",
                              filename=f"persona_{job_id}.mp4")
    return JSONResponse({"error": "not ready"}, status_code=404)




# ---------------------------------------------------------------------------
# Outfit swap ? preserves face, body & background; replaces only clothing
# Uses SAM2 for clothing segmentation mask + FLUX inpainting
# ---------------------------------------------------------------------------
# LoRA training from real uploaded frames (Pathway B)
# ---------------------------------------------------------------------------

@app.post("/train-lora-from-frames")
async def train_lora_from_frames(
    persona_id: str = Form(...),
    trigger_word: str = Form(...),
    appearance: str = Form(""),
    frames: list[UploadFile] = File(...),
):
    if not frames:
        return JSONResponse({"error": "No frames uploaded"}, status_code=400)
    if len(frames) < 5:
        return JSONResponse({"error": "Upload at least 5 images"}, status_code=400)

    jid = str(uuid.uuid4())[:8]
    set_job(jid, {"status": "running", "progress": 0, "stage": "uploading"})

    # Read all frame bytes eagerly (before background thread)
    frame_data = []
    for f in frames:
        data = await f.read()
        frame_data.append((f.filename or f"frame_{len(frame_data)}.jpg", data))

    def _run():
        try:
            import fal_client as _fal
            import zipfile, tempfile, pathlib, io

            tmp_dir = pathlib.Path(tempfile.mkdtemp())

            # -- Write frames + captions to disk --------------------------
            set_job(jid, {"status": "running", "progress": 5, "stage": "preparing"})
            caption = (
                f"{trigger_word}, "
                + (appearance.split(',')[0].strip() if appearance else "portrait of a person")
                + ", natural expression, photorealistic"
            )

            img_dir = tmp_dir / "images"
            img_dir.mkdir()
            for fname, data in frame_data:
                stem = pathlib.Path(fname).stem
                (img_dir / fname).write_bytes(data)
                (img_dir / f"{stem}.txt").write_text(caption)

            # -- Zip everything up -----------------------------------------
            zip_path = tmp_dir / "training.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for p in img_dir.iterdir():
                    zf.write(p, p.name)

            set_job(jid, {"status": "running", "progress": 15, "stage": "uploading_zip"})
            zip_fal_url = _fal.upload_file(str(zip_path))
            print(f"[{jid}] Training zip uploaded ? {zip_fal_url[:60]}")

            # -- Submit LoRA training job ----------------------------------
            set_job(jid, {"status": "running", "progress": 20, "stage": "training"})
            print(f"[{jid}] Submitting LoRA training for '{trigger_word}' ({len(frame_data)} images)...")

            result = _fal.subscribe("fal-ai/flux-lora-fast-training", arguments={
                "images_data_url":   zip_fal_url,
                "trigger_word":      trigger_word,
                "steps":             1000,
                "learning_rate":     4e-4,
                "batch_size":        1,
                "resolution":        "512,768,1024",
                "caption_dropout_rate": 0.05,
                "is_style":          False,
            }, with_logs=True)

            lora_file = result.get("diffusers_lora_file") or {}
            lora_url  = lora_file.get("url") if isinstance(lora_file, dict) else lora_file
            if not lora_url:
                raise ValueError(f"LoRA training returned no weights: {result}")

            print(f"[{jid}] LoRA trained ? {str(lora_url)[:60]}")

            # -- Persist LoRA weights permanently on our server ------------
            # fal CDN URLs expire in ~24h. Download and store locally so
            # the weights survive restarts (Railway volume) or at least the
            # current deployment lifetime.
            import requests as _req2
            LORA_DIR = Path("/app/loras")
            LORA_DIR.mkdir(parents=True, exist_ok=True)
            # Name by trigger_word (unambiguous) not persona_id (can be wrong persona)
            safe_trigger = "".join(c for c in trigger_word if c.isalnum() or c in "-_")
            lora_local = LORA_DIR / f"{safe_trigger}.safetensors"
            try:
                dl = _req2.get(lora_url, headers={"Authorization": f"Key {FAL_KEY}"}, timeout=180)
                dl.raise_for_status()
                lora_local.write_bytes(dl.content)
                print(f"[{jid}] LoRA saved locally ? {lora_local} ({len(dl.content)//1024}KB)")
                # Use a self-hosted URL so it never expires
                lora_serve_url = f"/lora-file/{safe_trigger}"
            except Exception as e:
                print(f"[{jid}] Warning: could not save LoRA locally ({e}), using fal URL")
                lora_serve_url = lora_url
            # Persist fal URL to registry so it survives Railway redeploys
            permanent_lora_url = _fal.upload_file(str(lora_local))
            # Save to Railway env var for permanent persistence
            try:
                import urllib.request as _ur
                _rw_token = os.environ.get("RAILWAY_TOKEN","")
                _rw_svc = os.environ.get("RAILWAY_SERVICE_ID","")
                _env_key = f"LORA_URL_{persona_id.upper().replace(' ','_')}"
                HARDCODED_LORAS[persona_id] = permanent_lora_url
                print(f"[{jid}] Saved LoRA URL to memory: {_env_key}={permanent_lora_url[:60]}")
            except Exception as _re:
                print(f"[{jid}] Could not save env var: {_re}")
            LORA_REGISTRY[persona_id] = {"local": str(lora_local), "fal_url": permanent_lora_url, "trigger_word": trigger_word}
            save_lora_registry(LORA_REGISTRY)

            # Clean up
            for f in img_dir.iterdir():
                try: f.unlink()
                except: pass
            try: img_dir.rmdir()
            except: pass
            try: zip_path.unlink()
            except: pass
            try: tmp_dir.rmdir()
            except: pass

            # Registry already saved above with correct fal_url key ? duplicate removed

            set_job(jid, {
                "status":       "complete",
                "progress":     100,
                "lora_url":     permanent_lora_url if "permanent_lora_url" in locals() else lora_serve_url,
                "trigger_word": trigger_word,
                "persona_id":   persona_id,
            })
            print(f"[{jid}] LoRA training complete")

        except Exception as e:
            print(f"[{jid}] LoRA training error: {e}")
            set_job(jid, {"status": "error", "error": str(e)})

    threading.Thread(target=_run, daemon=True).start()
    return {"job_id": jid, "status": "running"}


@app.get("/lora-job/{jid}")
async def get_lora_job(jid: str):
    job = get_job(jid)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return job


@app.get("/lora-file/{persona_id}")
async def serve_lora_file(persona_id: str):
    """Serve the locally-stored LoRA weights file."""
    LORA_DIR = Path("/app/loras")
    safe_pid = "".join(c for c in persona_id if c.isalnum() or c in "-_")
    lora_path = LORA_DIR / f"{safe_pid}.safetensors"
    if not lora_path.exists():
        return JSONResponse({"error": f"LoRA file not found for '{persona_id}'"}, status_code=404)
    return FileResponse(str(lora_path), media_type="application/octet-stream",
                        filename=f"{safe_pid}.safetensors")


# ---------------------------------------------------------------------------

@app.post("/swap-outfit")
async def swap_outfit(
    persona_id: str = Form(...),
    outfit: str = Form(...),
    outfit_color: str = Form(""),
    master_url_override: str = Form(""),
    lora_url: str = Form(""),
    trigger_word: str = Form(""),
    appearance: str = Form(""),
    sex: str = Form("female"),
    skill_context: str = Form(""),
    pose: str = Form("side"),
):
    """
    Swap outfit on the locked master portrait.
    If lora_url is provided: use FLUX Dev + LoRA (generates entire image ? best quality).
    Otherwise: FASHN virtual try-on + smart composite fallback.
    Returns {job_id, status:"running"} immediately.
    Poll /portrait-status/{jid} for completion.
    """
    import fal_client
    os.environ["FAL_KEY"] = FAL_KEY

    entry = MASTER_PORTRAITS.get(persona_id)
    # Fallback: check Supabase if not in memory
    if not entry and sb:
        try:
            rows = sb.table("portraits").select("*").execute().data
            rows = [r for r in rows if r["persona_name"].lower() == persona_id.lower()]
            if rows:
                entry = {"url": rows[0]["portrait_url"]}
                MASTER_PORTRAITS[persona_id] = entry
                print(f"[swap_outfit] Loaded portrait for {persona_id} from Supabase")
        except Exception as e:
            print(f"[swap_outfit] Supabase portrait lookup error: {e}")
    # Accept master_url from the browser if server lost it (Railway ephemeral filesystem)
    master_url = (entry or {}).get("url") or master_url_override.strip() or None
    if not master_url:
        return JSONResponse({"error": f"No locked portrait for '{persona_id}' ? lock a master portrait first"}, status_code=400)
    # Restore to in-memory dict so subsequent calls also work
    if not entry and master_url:
        MASTER_PORTRAITS[persona_id] = {"local": "", "url": master_url}
    jid = str(uuid.uuid4())[:8]
    set_job(jid, {"status": "running", "progress": 0, "stage": "starting"})

    outfit_prompt = f"{outfit_color} {outfit}".strip() if outfit_color else outfit
    use_lora = bool(lora_url.strip())

    def _run():
        try:
            import fal_client as _fal
            import requests as _req
            import tempfile, pathlib, io
            from PIL import Image, ImageFilter
            import numpy as np

            tmp_dir = pathlib.Path(tempfile.mkdtemp())

            # --------------------------------------------------------------
            # PATHWAY A ? LoRA + FLUX Dev (best quality, full regeneration)
            # Used when the persona has a trained LoRA URL.
            # --------------------------------------------------------------
            if use_lora:
                set_job(jid, {"status": "running", "progress": 10, "stage": "lora_generating"})
                tw = trigger_word.strip() or "person"
                # Build appearance description (first sentence, no outfit mention)
                base_appearance = appearance.split(',')[0].strip() if appearance else "person"

                # Resolve LoRA weights to a local file or re-upload to fal
                raw_lora_url = lora_url.strip()
                set_job(jid, {"status": "running", "progress": 12, "stage": "preparing_lora"})
                lora_tmp = tmp_dir / "lora_weights.safetensors"

                if raw_lora_url.startswith("/lora-file/"):
                    # Locally stored ? read directly from disk
                    pid_slug = raw_lora_url.split("/lora-file/")[-1]
                    safe_slug = "".join(c for c in pid_slug if c.isalnum() or c in "-_")
                    local_path = pathlib.Path("/app/loras") / f"{safe_slug}.safetensors"
                if not local_path.exists():
                    reg_entry = LORA_REGISTRY.get(persona_id) or LORA_REGISTRY.get(pid_slug)
                    if reg_entry and reg_entry.get("fal_url"):
                        print(f"[{jid}] Local LoRA missing, re-downloading from fal CDN...")
                        dl = _req.get(reg_entry["fal_url"], headers={"Authorization": f"Key {FAL_KEY}"}, timeout=180)
                        dl.raise_for_status()
                        local_path.parent.mkdir(parents=True, exist_ok=True)
                        local_path.write_bytes(dl.content)
                        print(f"[{jid}] LoRA restored from registry")
                    else:
                        # Hardcoded permanent fal URLs as last resort
                        HARDCODED_LORAS = {
                            "Vivienne": "https://v3b.fal.media/files/b/0aadab06/QU27nj5UoW1NIJ40q_O9S_vivienne_v1.safetensors",
                        }
                        hardcoded_url = HARDCODED_LORAS.get(persona_id)
                        if hardcoded_url:
                            print(f"[{jid}] Using hardcoded permanent LoRA URL for {persona_id}")
                            dl = _req.get(hardcoded_url, timeout=180)
                            dl.raise_for_status()
                            local_path.parent.mkdir(parents=True, exist_ok=True)
                            local_path.write_bytes(dl.content)
                            print(f"[{jid}] LoRA restored from hardcoded URL")
                        else:
                            # Try Supabase as final fallback
                            sb_url = None
                            if sb:
                                try:
                                    rows = sb.table("loras").select("*").execute().data
                                    rows = [r for r in rows if r["persona_name"].lower() == persona_id.lower()]
                                    if rows:
                                        sb_url = rows[0]["lora_url"]
                                        if sb_url and not sb_url.startswith("http"):
                                            print(f"[{jid}] Supabase lora_url is relative path, ignoring: {sb_url}")
                                            sb_url = None
                                        else:
                                            print(f"[{jid}] LoRA URL found in Supabase for {persona_id}")
                                except Exception as se:
                                    print(f"[{jid}] Supabase LoRA lookup error: {se}")
                            if sb_url:
                                dl = _req.get(sb_url, timeout=180)
                                dl.raise_for_status()
                                local_path.parent.mkdir(parents=True, exist_ok=True)
                                local_path.write_bytes(dl.content)
                                print(f"[{jid}] LoRA restored from Supabase URL")
                            else:
                                raise ValueError(f"LoRA not found locally and no registry entry for {persona_id} -- please retrain")
                    print(f"[{jid}] Using locally stored LoRA: {local_path}")
                    import shutil
                    shutil.copy(str(local_path), str(lora_tmp))
                else:
                    if raw_lora_url.startswith("/lora-file/"):
                        # Local file already exists - just copy it
                        import shutil as _shutil
                        print(f"[{jid}] Using existing local LoRA: {local_path}")
                        _shutil.copy(str(local_path), str(lora_tmp))
                    else:
                        # fal CDN URL ? download with auth header
                        print(f"[{jid}] Downloading LoRA from fal CDN...")
                        lora_resp = _req.get(
                            raw_lora_url,
                            headers={"Authorization": f"Key {FAL_KEY}"},
                            timeout=120,
                        )
                        lora_resp.raise_for_status()
                        lora_tmp.write_bytes(lora_resp.content)

                print(f"[{jid}] Uploading LoRA weights to fal...")
                fresh_lora_url = _fal.upload_file(str(lora_tmp))
                print(f"[{jid}] LoRA ready ? {fresh_lora_url[:60]}")

                # Upload master portrait as image reference so pose/props are preserved
                set_job(jid, {"status": "running", "progress": 20, "stage": "uploading_reference"})
                tmp_portrait = tmp_dir / "portrait.png"
                img_resp = _req.get(master_url, timeout=30)
                img_resp.raise_for_status()
                tmp_portrait.write_bytes(img_resp.content)
                portrait_ref_url = _fal.upload_file(str(tmp_portrait))
                print(f"[{jid}] Portrait reference uploaded ? {portrait_ref_url[:60]}")

                # Use sex form field directly ? skill files don't always have SEX: line
                # Use build_portrait_prompt so PORTRAIT SCENE from skill file is respected
                portrait_prompt = build_portrait_prompt(
                    appearance=base_appearance,
                    persona_age="",
                    outfit=outfit_prompt,
                    outfit_color="",
                    sex=sex,
                    skill_context=skill_context,
                    pose=pose,
                )
                # Prepend trigger word so LoRA recognises the face
                portrait_prompt = f"{tw}, {portrait_prompt}"
                print(f"[{jid}] LoRA pathway ? prompt: {portrait_prompt[:120]}...")
                _neg_prompt = ("facing camera directly, looking straight at camera, frontal portrait, direct eye contact with lens, head-on pose, body facing forward" if pose == "side" else "")
                gen_result = _fal.subscribe("fal-ai/flux-lora", arguments={
                    "prompt": portrait_prompt,
                    "negative_prompt": _neg_prompt,
                    "loras": [{"path": fresh_lora_url, "scale": 0.8 if pose == "side" else 1.0}],
                    **({} if pose == "side" else {"image_url": portrait_ref_url, "strength": 0.55}),
                    "num_inference_steps": 40,
                    "guidance_scale": 3.5,
                    "num_images": 1,
                    "image_size": {"width": 768, "height": 1024},
                    "enable_safety_checker": False,
                    "output_format": "png",
                })
                gen_imgs = gen_result.get("images") or []
                if not gen_imgs:
                    raise ValueError(f"LoRA generation returned no images: {gen_result}")
                out_url = gen_imgs[0]["url"] if isinstance(gen_imgs[0], dict) else gen_imgs[0]
                print(f"[{jid}] LoRA result ? {str(out_url)[:60]}")

                set_job(jid, {"status": "running", "progress": 85, "stage": "saving"})
                out_bytes = _req.get(out_url, timeout=60).content
                out_img = Image.open(io.BytesIO(out_bytes)).convert("RGB")
                out_path = OUTPUT_DIR / f"{jid}_portrait_0.png"
                out_img.save(str(out_path), "PNG")
                print(f"[{jid}] LoRA result saved ? {out_path}")

                set_job(jid, {
                    "status": "complete",
                    "progress": 100,
                    "images": [f"/portrait/{jid}/0"],
                    "method": "outfit-swap-lora",
                    "outfit": outfit_prompt,
                })
                print(f"[{jid}] Outfit swap complete (LoRA pathway)")
                return  # ? done, skip FASHN pathway below

            # --------------------------------------------------------------
            # PATHWAY B ? FASHN virtual try-on + smart composite (fallback)
            # --------------------------------------------------------------

            # -- Step 1: Download master portrait & upload to fal.ai -------
            set_job(jid, {"status": "running", "progress": 5, "stage": "uploading_portrait"})
            print(f"[{jid}] Fetching master portrait...")
            tmp_portrait = tmp_dir / "portrait.png"
            img_resp = _req.get(master_url, timeout=30)
            img_resp.raise_for_status()
            tmp_portrait.write_bytes(img_resp.content)
            portrait_fal_url = _fal.upload_file(str(tmp_portrait))
            print(f"[{jid}] Portrait uploaded ? {portrait_fal_url[:60]}")

            # -- Step 2: Generate flat-lay garment image from text prompt --
            # Strengthen the colour name so FLUX doesn't drift to similar hues
            set_job(jid, {"status": "running", "progress": 20, "stage": "generating_garment"})
            # Extract any colour words and amplify them
            colour_emphasis = f"exact colour as described: {outfit_prompt},"
            garment_gen_prompt = (
                f"flat-lay product photo of {outfit_prompt}, "
                f"{colour_emphasis} "
                f"isolated on pure white background, fashion editorial, "
                f"professional clothing photography, no model, no person, "
                f"centered, high detail, sharp focus, "
                f"accurate colour, no colour shift"
            )
            print(f"[{jid}] Generating garment image: {garment_gen_prompt[:80]}...")
            garment_result = _fal.subscribe("fal-ai/flux/dev", arguments={
                "prompt": garment_gen_prompt,
                "num_inference_steps": 40,
                "guidance_scale": 4.5,
                "num_images": 1,
                "image_size": {"width": 768, "height": 1024},
                "enable_safety_checker": False,
            })
            garment_imgs = garment_result.get("images") or []
            if not garment_imgs:
                raise ValueError(f"FLUX garment generation returned no images: {garment_result}")
            garment_url = garment_imgs[0]["url"]
            print(f"[{jid}] Garment image generated ? {garment_url[:60]}")

            # -- Step 3: FASHN v1.6 Virtual Try-On -------------------------
            set_job(jid, {"status": "running", "progress": 50, "stage": "tryon"})
            print(f"[{jid}] Running FASHN v1.6 try-on...")
            tryon_result = _fal.subscribe("fal-ai/fashn/tryon/v1.6", arguments={
                "model_image":        portrait_fal_url,
                "garment_image":      garment_url,
                "category":           "auto",
                "mode":               "quality",
                "garment_photo_type": "flat-lay",
                "segmentation_free":  True,
                "num_samples":        1,
            })

            tryon_imgs = tryon_result.get("images") or []
            if not tryon_imgs:
                raise ValueError(f"FASHN try-on returned no images: {tryon_result}")
            out_url = tryon_imgs[0]["url"] if isinstance(tryon_imgs[0], dict) else tryon_imgs[0]
            print(f"[{jid}] Try-on result ? {str(out_url)[:60]}")

            # -- Step 4: Smart composite ? restore background, hands, face -
            # FASHN rewrites the whole image; we want ONLY the clothing pixels
            # from FASHN and everything else (background, microphone, hands,
            # face, jewellery) from the original portrait.
            set_job(jid, {"status": "running", "progress": 75, "stage": "compositing"})
            print(f"[{jid}] Compositing clothing onto original background...")

            from rembg import remove as rembg_remove

            # Load original and FASHN result
            orig_img  = Image.open(str(tmp_portrait)).convert("RGBA")
            fashn_bytes = _req.get(out_url, timeout=60).content
            fashn_img = Image.open(io.BytesIO(fashn_bytes)).convert("RGBA")

            # Match sizes
            if fashn_img.size != orig_img.size:
                fashn_img = fashn_img.resize(orig_img.size, Image.LANCZOS)

            w, h = orig_img.size

            # Person segmentation mask from original (clothing region proxy)
            orig_rgb = orig_img.convert("RGB")
            person_mask_raw = rembg_remove(orig_rgb, only_mask=True)
            person_mask = np.array(person_mask_raw.convert("L")).astype(np.float32) / 255.0

            # Restrict to clothing zone only:
            #   - exclude top 22 % ? face, neck, hair
            #   - exclude bottom 20 % ? hands, lap, lower legs
            clothing_mask = person_mask.copy()
            face_cut = int(h * 0.22)
            hand_cut = int(h * 0.80)
            clothing_mask[:face_cut, :] = 0
            clothing_mask[hand_cut:, :]  = 0

            # Feather edges so the seam isn't hard
            mask_pil = Image.fromarray((clothing_mask * 255).astype(np.uint8))
            mask_pil = mask_pil.filter(ImageFilter.GaussianBlur(radius=10))
            clothing_mask = np.array(mask_pil).astype(np.float32) / 255.0

            # Blend: original everywhere, FASHN only in clothing zone
            orig_arr  = np.array(orig_img).astype(np.float32)
            fashn_arr = np.array(fashn_img).astype(np.float32)
            alpha = clothing_mask[:, :, np.newaxis]
            composited = orig_arr * (1.0 - alpha) + fashn_arr * alpha
            composited = np.clip(composited, 0, 255).astype(np.uint8)

            out_img = Image.fromarray(composited, "RGBA").convert("RGB")

            # -- Step 5: Save output ----------------------------------------
            set_job(jid, {"status": "running", "progress": 90, "stage": "saving"})
            out_path = OUTPUT_DIR / f"{jid}_portrait_0.png"
            out_img.save(str(out_path), "PNG")
            print(f"[{jid}] Composited result saved ? {out_path}")

            # Clean up temp files
            for f in tmp_dir.iterdir():
                try: f.unlink()
                except: pass
            try: tmp_dir.rmdir()
            except: pass

            set_job(jid, {
                "status": "complete",
                "progress": 100,
                "images": [f"/portrait/{jid}/0"],
                "method": "outfit-swap-fashn-composite",
                "outfit": outfit_prompt,
            })
            print(f"[{jid}] Outfit swap complete (FASHN + background restore)")

        except Exception as e:
            print(f"[{jid}] Outfit swap error: {e}")
            set_job(jid, {"status": "error", "error": str(e)})

    threading.Thread(target=_run, daemon=True).start()
    return {"job_id": jid, "status": "running"}


@app.post("/generate-description")
async def generate_description(
    script: str = Form(...),
    persona_name: str = Form(...),
    niche: str = Form(...),
    platform: str = Form("all")   # tiktok | instagram | youtube | all
):
    """Generate social media descriptions/captions from a video script."""
    from groq import Groq
    client = Groq(api_key=GROQ_KEY)

    prompt = f"""You are a social media copywriter for {persona_name}, a creator in the {niche} niche posting short-form vertical video.

The video script is:
\"\"\"
{script}
\"\"\"

Write platform-optimised captions for this video. Return ONLY a JSON object with these keys:
{{
  "tiktok": "TikTok caption ? hook line, 2-3 lines max, 3-5 relevant hashtags, ends with a CTA question",
  "instagram": "Instagram caption ? 3-5 sentences expanding slightly on the script's core truth, line breaks between thoughts, 5-8 hashtags on a new line at the end",
  "youtube": "YouTube Shorts description ? 3 to 5 sentences: open with a strong hook that names the core truth of the video, expand on why it matters, add a line inviting the viewer to follow for more content like this, then 5-8 relevant hashtags on a new line. Rich, complete and worth reading ? not a throwaway line."
}}

Rules:
- Keep the voice and tone of the script ? warm, direct, specific
- Never use generic hashtags like #motivation #love ? make them specific to the content
- The hook line for TikTok should mirror the script opening or amplify the claim
- No emojis except sparingly on Instagram (1-2 max)
- Do not invent facts not in the script
- Hashtags must be lowercase, no spaces

Return only the JSON object, nothing else."""

    try:
        resp = client.chat.completions.create(
            model="qwen/qwen3.8-27b",  # fast model ? no thinking phase, responds in ~3s
            messages=[{"role": "user", "content": prompt}],
            max_tokens=700,
            temperature=0.7,
        )
        raw = resp.choices[0].message.content.strip()
        import re as _re
        raw = raw.replace('```json', '').replace('```', '').strip()
        start = raw.find('{')
        end = raw.rfind('}')
        if start != -1 and end != -1:
            raw = raw[start:end+1]
        result = json.loads(raw)
        return result
    except Exception as e:
        return {"error": str(e), "tiktok": "", "instagram": "", "youtube": ""}

@app.get("/proxy-image")
async def proxy_image(url: str):
    """Proxy an external image URL through the backend to avoid CORS issues.
    Used by the frontend to fetch fal.ai CDN portraits as blobs."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(url)
            r.raise_for_status()
            content_type = r.headers.get("content-type", "image/jpeg")
            from fastapi.responses import Response
            return Response(content=r.content, media_type=content_type)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=502)



@app.get("/fal-files")
async def list_fal_files():
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(
            "https://rest.alpha.fal.ai/storage/upload/list",
            headers={"Authorization": f"Key {FAL_KEY}"}
        )
        if r.status_code != 200:
            return {"error": r.text[:200], "status": r.status_code}
        data = r.json()
        # Filter for safetensors files only
        files = [f for f in (data.get("files") or data if isinstance(data, list) else []) 
                 if isinstance(f, dict) and ".safetensors" in str(f.get("url","") or f.get("file_name",""))]
        return {"files": files, "raw_sample": str(data)[:500]}


# -------------------------------------------------------
# VIDEO ENHANCEMENT ? ffmpeg shot-variation pass
# -------------------------------------------------------
@app.get("/download-enhanced/{eid}")
async def download_enhanced(eid: str):
    import re
    if not re.match(r"^[a-f0-9]{8}$", eid):
        return JSONResponse({"error": "invalid id"}, status_code=400)
    p = OUTPUT_DIR / f"{eid}_enhanced.mp4"
    if not p.exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(str(p), media_type="video/mp4", filename=f"mediahouz-enhanced-{eid}.mp4")


@app.post("/enhance-video")
async def enhance_video(video_url: str = Form(...), effects: str = Form("zoom_in,mirror,brighten")):
    import subprocess, tempfile, os, json as _json, shutil
    import httpx
    effect_list = [e.strip() for e in effects.split(",") if e.strip()] or ["zoom_in","mirror","brighten"]
    tmp = tempfile.mkdtemp()
    inp       = os.path.join(tmp, "input.mp4")
    vid_only  = os.path.join(tmp, "video_only.mp4")   # video-only after xfade
    audio_proc= os.path.join(tmp, "audio_proc.aac")   # audio extracted & processed
    out       = os.path.join(tmp, "enhanced.mp4")      # final mux
    fade = 0.15  # short xfade ? visual effect only, never touches audio
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.get(video_url); resp.raise_for_status()
        with open(inp, "wb") as f: f.write(resp.content)

        probe = subprocess.run(
            ["ffprobe","-v","error","-show_entries","format=duration:stream=width,height","-of","json",inp],
            capture_output=True, text=True, timeout=30)
        pd  = _json.loads(probe.stdout)
        dur = float(pd["format"]["duration"])
        W   = int(pd["streams"][0]["width"])
        H   = int(pd["streams"][0]["height"])
        n   = len(effect_list); seg_dur = dur / n

        def get_vf(ef):
            if ef == "zoom_in":
                cw=(int(W*75/100)//2)*2; ch=(int(H*75/100)//2)*2
                return f"crop={cw}:{ch}:enable='gte(t,6.5)',scale={W}:{H}"
            if ef == "mirror":      return "hflip=enable='gte(t,6.5)'"
            if ef == "brighten":    return "eq=brightness=0.06:contrast=1.1"
            if ef == "contrast":    return "eq=contrast=1.4:brightness=-0.02"
            if ef == "speed_up":    return "null"  # disabled: would break lip sync
            if ef == "vignette":    return "vignette=PI/4"
            if ef == "film_grain":  return "noise=alls=20:allf=t"
            if ef == "letterbox":
                bars=(int(H*0.12)//2)*2
                return f"pad={W}:{H+bars}:0:{bars//2}:black,crop={W}:{H}"
            return "null"

        def run(cmd):
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if r.returncode != 0: raise RuntimeError(r.stderr[-1200:])

        # -- Step 1: extract + post-process audio from original (continuous track) --
        # Compressor ? 150 Hz warmth boost ? broadcast loudness normalise
        audio_af = (
            "acompressor=threshold=-20dB:ratio=4:attack=5:release=50,"
            "equalizer=f=150:width_type=o:width=2:g=3,"
            "loudnorm=I=-16:TP=-1.5:LRA=11"
        )
        run(["ffmpeg","-y","-i",inp,"-vn","-af",audio_af,
             "-c:a","aac","-b:a","192k", audio_proc])

        # -- Step 2: video-only segments (-an = no audio embedded) ----------------
        segments = []
        for i, ef in enumerate(effect_list):
            sp = os.path.join(tmp, f"seg{i}.mp4")
            ss = round(i * seg_dur, 3)
            cmd = ["ffmpeg","-y","-ss",str(ss),"-i",inp]
            if i < n-1: cmd += ["-t", str(round(seg_dur, 3))]
            cmd += ["-vf", get_vf(ef), "-an",          # no audio in segment
                    "-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p", sp]
            run(cmd); segments.append(sp)

        # -- Step 3: xfade video-only segments ------------------------------------
        if n == 1:
            shutil.copy(segments[0], vid_only)
        else:
            # Hard cuts only - xfade blends frames which breaks lip sync
            inp_args = []
            for seg in segments: inp_args += ["-i", seg]
            fc = "".join(f"[{i}:v]" for i in range(n))
            fc += f"concat=n={n}:v=1:a=0[vout]"
            run(["ffmpeg","-y"] + inp_args +
                ["-filter_complex",fc,"-map","[vout]",
                 "-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p", vid_only])

        # -- Step 4: mux processed video + processed audio ------------------------
        _vp2 = subprocess.run(
            ["ffprobe","-v","error","-show_entries","format=duration","-of","json",vid_only],
            capture_output=True, text=True, timeout=30)
        _vid_dur = float(_json.loads(_vp2.stdout)["format"]["duration"])
        run(["ffmpeg","-y","-i",vid_only,"-i",audio_proc,
             "-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","192k",
             "-t",str(round(_vid_dur,3)),"-movflags","+faststart", out])

        import uuid as _uuid, shutil as _shutil
        eid      = str(_uuid.uuid4())[:8]
        out_path = OUTPUT_DIR / f"{eid}_enhanced.mp4"
        _shutil.copy(out, str(out_path))
        return JSONResponse({"enhanced_url": f"/download-enhanced/{eid}", "eid": eid})
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)









@app.get("/home")
async def homepage():
    from fastapi.responses import FileResponse
    return FileResponse("static/mediahouz-home.html", media_type="text/html")

# -- ONE-SHOT: repair cp1252 mojibake in jobs.json ----------------------------
@app.post("/admin/fix-encoding")
async def admin_fix_encoding(secret: str = Form(...)):
    if secret != os.environ.get("ADMIN_SECRET", "fix-encoding-2026"):
        return JSONResponse({"error": "forbidden"}, status_code=403)

    def fix_str(s):
        if not isinstance(s, str): return s
        out = []; i = 0
        while i < len(s):
            if ord(s[i]) <= 0x7F:
                out.append(s[i]); i += 1; continue
            j = i
            while j < len(s) and ord(s[j]) > 0x7F: j += 1
            chunk = s[i:j]; recovered = None
            for n in range(len(chunk), 0, -1):
                try:
                    bs = bytearray()
                    for c in chunk[:n]:
                        cp = ord(c)
                        bs.append(cp if 0x80 <= cp <= 0x9F else ord(c.encode("cp1252")))
                    dec = bs.decode("utf-8")
                    recovered = (dec, n); break
                except: pass
            if recovered:
                out.append(recovered[0]); i += recovered[1]
            else:
                out.append(chunk[0]); i += 1
        return "".join(out)

    def fix_val(v):
        if isinstance(v, str):  return fix_str(v)
        if isinstance(v, list): return [fix_val(x) for x in v]
        if isinstance(v, dict): return {k: fix_val(x) for k, x in v.items()}
        return v

    jobs = load_jobs()
    fixed = fix_val(jobs)
    save_jobs(fixed)
    changed = sum(1 for jid in fixed if str(fixed[jid]) != str(jobs.get(jid,{})))
    return {"status": "done", "jobs_processed": len(fixed)}


# ---------------------------------------------------------------------------
# Folders
# ---------------------------------------------------------------------------
@app.get("/folders")
async def get_folders(authorization: str = Header(None)):
    if not sb: return []
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    r = sb.table("folders").select("*").eq("user_id", uid).order("created_at").execute()
    return r.data or []

@app.post("/folders")
async def create_folder(request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    d = await request.json()
    row = {"user_id": uid, "name": d.get("name","New Folder"), "icon": d.get("icon","folder"), "persona_id": d.get("persona_id")}
    r = sb.table("folders").insert(row).execute()
    return r.data[0] if r.data else {}

@app.delete("/folders/{fid}")
async def delete_folder(fid: str, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    sb.table("folders").delete().eq("id", fid).eq("user_id", uid).execute()
    return {"ok": True}

# ---------------------------------------------------------------------------
# Saved Scripts
# ---------------------------------------------------------------------------
@app.get("/scripts")
async def get_scripts(authorization: str = Header(None)):
    if not sb: return []
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    r = sb.table("saved_scripts").select("*").eq("user_id", uid).order("created_at", desc=True).execute()
    return r.data or []

@app.post("/scripts")
async def save_script(request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    d = await request.json()
    row = {"user_id": uid, "title": d.get("title","Untitled"), "content": d.get("content",""),
           "instructions": d.get("instructions",""), "persona_id": d.get("persona_id"),
           "persona_name": d.get("persona_name",""), "niche": d.get("niche",""), "folder_id": d.get("folder_id")}
    r = sb.table("saved_scripts").insert(row).execute()
    return r.data[0] if r.data else {}

@app.patch("/scripts/{sid}")
async def update_script(sid: str, request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    d = await request.json()
    r = sb.table("saved_scripts").update(d).eq("id", sid).eq("user_id", uid).execute()
    return r.data[0] if r.data else {}

@app.delete("/scripts/{sid}")
async def delete_script(sid: str, authorization: str = Header(None)):
    if not sb: raise HTTPException(503, "DB unavailable")
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401, "Unauthorized")
    sb.table("saved_scripts").delete().eq("id", sid).eq("user_id", uid).execute()
    return {"ok": True}



















# ═══ CINEMATIC PIPELINE ════════════════════════════════════════════════
import sys as _sys
from pathlib import Path as _Path
_BR = _Path(__file__).parent
if str(_BR) not in _sys.path: _sys.path.insert(0, str(_BR))
from cinematic.script_writer  import write_script        as _cw
from cinematic.clip_generator import generate_all_clips  as _cg
from cinematic.assembler      import assemble             as _ca
from cinematic.publisher      import publish_all          as _cp

async def run_cinematic_pipeline(jid,prompt,style,aspect_ratio,num_scenes,music_path,burn_captions,use_pro,reference_image_url,publish_to,caption):
    import asyncio as _aio
    clips_dir  = _Path(f"/tmp/cinematic/{jid}/clips"); clips_dir.mkdir(parents=True,exist_ok=True)
    out_dir    = _Path(OUTPUT_DIR); out_dir.mkdir(parents=True,exist_ok=True)
    out_path   = out_dir / f"cinematic_{jid}.mp4"
    def _p(s,n): set_job(jid,{"status":"running","stage":s,"progress":n})
    try:
        _p("writing_script",5)
        scenes = _cw(prompt,style=style,num_scenes=num_scenes)
        set_job(jid,{"scenes":scenes})
        _p("generating_clips",15)
        loop  = _aio.get_event_loop()
        clips = await loop.run_in_executor(None,lambda:_cg(scenes,output_dir=clips_dir,aspect_ratio=aspect_ratio,use_pro=use_pro,reference_image_url=reference_image_url or None))
        _p("assembling",75)
        music = _Path(music_path) if music_path and _Path(music_path).exists() else None
        final = await loop.run_in_executor(None,lambda:_ca(clips=clips,scenes=scenes,output_path=out_path,aspect_ratio=aspect_ratio,music_path=music,burn_captions=burn_captions))
        _p("uploading",88)
        with open(final,"rb") as _f: pub_url = fal_client.upload(_f,content_type="video/mp4")
        pub_res = {}
        if publish_to:
            _p("publishing",93)
            pub_res = _cp(video_path=final,caption=caption or f"{prompt} #cinematic #mediahouz",title=prompt[:100],video_public_url=pub_url,platforms=publish_to)
        set_job(jid,{"status":"done","stage":"complete","progress":100,"output":str(final),"output_url":pub_url,"scenes":scenes,"published":pub_res})
    except Exception as _e:
        import traceback as _tb
        set_job(jid,{"status":"error","error":str(_e),"trace":_tb.format_exc()[-2000:]})
        print(f"[cinematic:{jid}] ERROR: {_e}")

@app.post("/generate-cinematic")
async def generate_cinematic(prompt:str=Form(...),style:str=Form("cinematic"),aspect_ratio:str=Form("9:16"),num_scenes:int=Form(5),music_track:str=Form(""),burn_captions:bool=Form(False),use_pro:bool=Form(True),reference_image_url:str=Form(""),publish_to:str=Form(""),caption:str=Form("")):
    import uuid as _u, asyncio as _a2
    jid = str(_u.uuid4())[:8]
    mp  = f"/app/static/music/{MUSIC_TRACKS[music_track]}" if music_track and music_track in MUSIC_TRACKS else ""
    pl  = [p.strip() for p in publish_to.split(",") if p.strip()]
    set_job(jid,{"status":"queued","stage":"queued","progress":0,"prompt":prompt,"type":"cinematic"})
    _a2.create_task(run_cinematic_pipeline(jid,prompt,style,aspect_ratio,num_scenes,mp,burn_captions,use_pro,reference_image_url,pl,caption))
    return {"job_id":jid,"status":"queued"}

@app.get("/cinematic-status/{job_id}")
async def cinematic_status(job_id:str):
    j=get_job(job_id); return j if j else {"error":"not found"}

@app.get("/cinematic-download/{job_id}")
async def cinematic_download(job_id:str):
    from fastapi.responses import FileResponse as _FR
    j=get_job(job_id)
    if not j: return {"error":"not found"}
    if j.get("status")!="done": return {"error":"not ready","status":j.get("status")}
    o=j.get("output")
    if not o or not _Path(o).exists(): return {"error":"output missing"}
    return _FR(o,media_type="video/mp4",filename=f"mediahouz-cinematic-{job_id}.mp4")
# ═══ END CINEMATIC PIPELINE ════════════════════════════════════════════════
