"""
api/routes/scripts.py
Save, list, edit, delete user scripts.
"""
from __future__ import annotations
import json
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import Script, Persona, get_session
from ..auth import User, get_current_user

router = APIRouter(prefix="/api/scripts", tags=["scripts"])

PIPELINE_ROOT = Path(os.getenv("PIPELINE_ROOT", Path(__file__).parents[2] / "pipeline"))
SKILL_DIR     = Path(os.getenv("SKILL_DIR", PIPELINE_ROOT))


class ScriptCreate(BaseModel):
    name:         str = ""
    niche:        str = ""
    mode:         str = "cinematic"
    skill_sheet:  str = ""   # full text content OR filename
    scenes_count: int = 4
    location:     str = ""
    situation:    str = ""
    persona_id:   Optional[int] = None


def _vlog_brief_for(body, skill_text: str) -> str:
    """The vlog brief (typed situation and/or short text in the skill-sheet box), or '' if not a vlog."""
    try:
        from pipeline.lifestyle_script_writer import vlog_brief_from
    except ImportError:
        from mediahouz.pipeline.lifestyle_script_writer import vlog_brief_from
    return vlog_brief_from(body.situation or body.location or "", skill_text, body.mode)


class ScriptUpdate(BaseModel):
    name:       Optional[str]  = None
    scenes_json: Optional[str] = None


@router.post("/generate")
def generate_script(body: ScriptCreate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """Generate a new script from a skill sheet (text content) and save it."""
    import tempfile

    skill_text = body.skill_sheet.strip()

    # If it looks like a filename (no newlines, ends with .txt/.md), try loading from disk
    if skill_text and '\n' not in skill_text and skill_text.endswith(('.txt', '.md')):
        sheet_path = SKILL_DIR / skill_text
        if sheet_path.exists():
            skill_text = sheet_path.read_text()

    if str(PIPELINE_ROOT) not in sys.path:
        sys.path.insert(0, str(PIPELINE_ROOT))

    # Write skill text to a temp file for the script writers
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as tf:
        tf.write(skill_text)
        tmp_path = Path(tf.name)

    vlog_brief = "" if body.mode in ("talking_head", "narrative_comedy") else _vlog_brief_for(body, skill_text)
    print(f"[scripts] mode={body.mode!r} situation={len(body.situation or '')} chars "
          f"skill_text={len(skill_text)} chars -> writer="
          f"{'vlog' if vlog_brief else ('talking_head' if body.mode == 'talking_head' else 'comedy' if body.mode == 'narrative_comedy' else 'lifestyle/property')}",
          flush=True)

    try:
        if body.mode == "talking_head":
            from persona_script_writer import write_persona_scripts
            scripts = write_persona_scripts(tmp_path, num_options=4)
            # Save first option as the default; user will pick one later
            script = Script(
                user_id=user.id,
                persona_id=body.persona_id,
                name=body.name or "Script options",
                niche=body.niche,
                mode=body.mode,
                scenes_json=json.dumps(scripts),
                skill_sheet=body.skill_sheet,
            )
            session.add(script); session.commit(); session.refresh(script)
            return {"script_id": script.id, "name": script.name, "scripts": scripts, "mode": "talking_head"}
        elif body.mode == "narrative_comedy":
            from comedy_script_writer import write_comedy_script
            scenes = write_comedy_script(tmp_path, situation=body.situation)
        elif vlog_brief:
            # Vlog: the host does a real activity, a voiceover narrates over the footage (no lip sync)
            try:
                from pipeline.lifestyle_script_writer import write_vlog_script
            except ImportError:
                from mediahouz.pipeline.lifestyle_script_writer import write_vlog_script
            persona = session.get(Persona, body.persona_id) if body.persona_id else None
            if persona and persona.user_id != user.id:
                persona = None
            print("[scripts] Vlog brief detected -> write_vlog_script", flush=True)
            num_scenes = max(2, min(int(body.scenes_count or 4), 6))
            try:
                scenes = write_vlog_script(
                    vlog_brief,
                    num_scenes=num_scenes,
                    character_description=(persona.character_description if persona else ""),
                    voice_tone=(persona.voice_tone if persona else ""),
                )
            except ValueError as exc:
                raise HTTPException(400, str(exc))
        else:
            # Detect lifestyle persona skill sheets by content keywords
            is_lifestyle = any(kw in skill_text[:2000].lower() for kw in [
                "private jet", "private aviation", "superyacht", "yacht", "f1", "formula 1",
                "paddock", "helicopter", "michelin", "penthouse", "luxury estate",
                "lifestyle", "elite", "extravagance"
            ])
            if is_lifestyle:
                try:
                    from pipeline.lifestyle_script_writer import write_lifestyle_script
                except ImportError:
                    from mediahouz.pipeline.lifestyle_script_writer import write_lifestyle_script
                print(f"[scripts] Detected lifestyle skill sheet → lifestyle_script_writer", flush=True)
                num_scenes = max(2, min(int(body.scenes_count or 4), 6))
                scenes = write_lifestyle_script(tmp_path, situation=body.situation or body.location or "", num_scenes=num_scenes)
            else:
                from skill_script_writer import write_skill_script
                num_scenes = max(2, min(int(body.scenes_count or 4), 6))
                scenes = write_skill_script(tmp_path, location=body.location, num_scenes=num_scenes)
    finally:
        tmp_path.unlink(missing_ok=True)

    script = Script(
        user_id=user.id,
        persona_id=body.persona_id,
        name=body.name,
        niche=body.niche,
        mode=body.mode,
        scenes_json=json.dumps(scenes),
        skill_sheet=body.skill_sheet,
    )
    session.add(script); session.commit(); session.refresh(script)
    return {"script_id": script.id, "name": script.name, "scenes": scenes}


@router.post("")
def save_script(body: dict, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """Save a pre-written script (scenes already provided)."""
    script = Script(
        user_id=user.id,
        name=body.get("name", "Untitled script"),
        niche=body.get("niche", ""),
        mode=body.get("mode", "cinematic"),
        scenes_json=json.dumps(body.get("scenes", [])),
        skill_sheet=body.get("skill_sheet", ""),
    )
    session.add(script); session.commit(); session.refresh(script)
    return {"script_id": script.id}


@router.get("")
def list_scripts(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    scripts = session.exec(select(Script).where(Script.user_id == user.id).order_by(Script.updated_at.desc())).all()
    return [
        {
            "script_id":  s.id,
            "name":       s.name,
            "niche":      s.niche,
            "mode":       s.mode,
            "skill_sheet": s.skill_sheet,
            "scenes":     json.loads(s.scenes_json),
            "created_at": s.created_at,
            "updated_at": s.updated_at,
        }
        for s in scripts
    ]


@router.get("/{script_id}")
def get_script(script_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    s = session.get(Script, script_id)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Script not found")
    return {"script_id": s.id, "name": s.name, "niche": s.niche, "mode": s.mode, "scenes": json.loads(s.scenes_json)}


@router.patch("/{script_id}")
def update_script(script_id: int, body: ScriptUpdate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    s = session.get(Script, script_id)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Script not found")
    if body.name is not None:
        s.name = body.name
    if body.scenes_json is not None:
        s.scenes_json = body.scenes_json
    s.updated_at = datetime.utcnow()
    session.add(s); session.commit()
    return {"script_id": s.id, "updated": True}


@router.delete("/{script_id}")
def delete_script(script_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    s = session.get(Script, script_id)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Script not found")
    session.delete(s); session.commit()
    return {"deleted": script_id}
