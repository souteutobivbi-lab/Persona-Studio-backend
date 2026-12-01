import re, sys

f = r"C:\Users\agnie\projects\persona-studio-backend\main.py"
txt = open(f, encoding="utf-8").read()

# 1. Add lora_url + trigger_word Form fields after preroll
txt = txt.replace(
    '    preroll: bool = Form(False),\n):',
    '    preroll: bool = Form(False),\n    lora_url: str = Form(""),\n    trigger_word: str = Form(""),\n):'
)

# 2. Pass them to run_video_pipeline
txt = txt.replace(
    'script_text=script, caption_style=caption_style, preroll=preroll))',
    'script_text=script, caption_style=caption_style, preroll=preroll, lora_url=lora_url, trigger_word=trigger_word))'
)

# 3. Add to function signature
txt = txt.replace(
    'async def run_video_pipeline(jid, portrait_path, audio_path, scene_path=None, music_path=None, script_text=None, caption_style=None, preroll=False):',
    'async def run_video_pipeline(jid, portrait_path, audio_path, scene_path=None, music_path=None, script_text=None, caption_style=None, preroll=False, lora_url="", trigger_word=""):'
)

# 4. Replace Groq prompt (skill-sheet context instead of script only)
old_groq = '''                    messages=[{"role": "user", "content": (
                        f"Script: {script_text[:350]}\\n\\n"
                        "Write ONE 4-second cinematic opening shot (12-18 words) that is a visual metaphor for this script\'s core emotional idea. "
                        "Make the viewer ask what is this about before anyone speaks. "
                        "No people. Slow camera movement. Cinematic light. Vertical frame. "
                        "Can be interior, exterior, abstract or symbolic. "
                        "Return ONLY the shot description, nothing else, no quotes."
                    )}],
                    max_tokens=50, temperature=0.7'''
new_groq = '''                    messages=[{"role": "user", "content": (
                        "You are generating a cinematic opening shot for a short-form video by Vivienne, a 28-year-old British-Nigerian woman based in London who talks about relationships, self-worth and motivation.\\n\\n"
                        "Her world: warm London interiors, terracotta and cream tones, lush tropical plants, afternoon golden light, contemporary open-plan spaces with wooden floors and floor-to-ceiling windows, cream upholstered chairs, home offices with trailing plants and books.\\n\\n"
                        f"Script topic: {script_text[:200] if script_text else \'relationships and self-worth\'}\\n\\n"
                        "Write ONE 4-second cinematic opening shot (12-18 words). "
                        "Set in Vivienne\'s warm London world — arriving at a beautiful home, an entrance hall, a light-filled living room, or a lush interior. "
                        "Slow camera movement. Warm cinematic light. Vertical 9:16 frame. "
                        "Return ONLY the shot description, nothing else, no quotes."
                    )}],
                    max_tokens=50, temperature=0.7'''

# 5. Replace the minimax call with LoRA branch + image-to-video
old_minimax = '''                pr_result = fal_client.subscribe(
                    "fal-ai/minimax/video-01",
                    arguments={"prompt": scene_prompt, "duration": 4, "aspect_ratio": "9:16"}
                )'''
new_minimax = '''                # If LoRA available: generate character-consistent frame then animate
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
                _minimax_args = {"prompt": scene_prompt, "duration": 4, "aspect_ratio": "9:16"}
                if first_frame_url:
                    _minimax_args["first_frame_image"] = first_frame_url
                pr_result = fal_client.subscribe(
                    "fal-ai/minimax/video-01",
                    arguments=_minimax_args
                )'''

# Apply changes 4 and 5
if old_groq in txt:
    txt = txt.replace(old_groq, new_groq)
    print("OK: Groq prompt updated")
else:
    print("WARN: Groq prompt not found - check manually")

if old_minimax in txt:
    txt = txt.replace(old_minimax, new_minimax)
    print("OK: minimax call updated with LoRA branch")
else:
    print("WARN: minimax call not found - check manually")

# Verify changes 1-3
if 'lora_url: str = Form("")' in txt:
    print("OK: lora_url Form field added")
else:
    print("WARN: lora_url Form field not added")

if 'trigger_word=trigger_word))' in txt:
    print("OK: trigger_word passed to pipeline")
else:
    print("WARN: trigger_word not passed to pipeline")

open(f, "w", encoding="utf-8").write(txt)
print("DONE: file saved")
