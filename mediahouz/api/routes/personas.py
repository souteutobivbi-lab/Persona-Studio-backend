"""
api/routes/personas.py
Create, list, update, delete personas.
"""
from __future__ import annotations
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import Persona, get_session
from ..auth import User, get_current_user

router = APIRouter(prefix="/api/personas", tags=["personas"])


class PersonaCreate(BaseModel):
    name:          str
    niche:         str
    audience:      str
    voice_tone:    str
    lora_style:    str = "Cinematic Gold"
    signature_situations: list[str] = []
    recurring_prop: str = ""
    avatar_color:  str = "linear-gradient(135deg,#9b59b6,#6c3483)"


class PersonaUpdate(BaseModel):
    name:          Optional[str] = None
    niche:         Optional[str] = None
    audience:      Optional[str] = None
    voice_tone:    Optional[str] = None
    lora_style:    Optional[str] = None
    signature_situations: Optional[list[str]] = None
    recurring_prop: Optional[str] = None


@router.post("")
def create_persona(body: PersonaCreate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = Persona(
        user_id=user.id,
        name=body.name,
        niche=body.niche,
        audience=body.audience,
        voice_tone=body.voice_tone,
        lora_style=body.lora_style,
        signature_situations=json.dumps(body.signature_situations),
        recurring_prop=body.recurring_prop,
        avatar_color=body.avatar_color,
    )
    session.add(p); session.commit(); session.refresh(p)
    return _fmt(p)


@router.get("")
def list_personas(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    ps = session.exec(select(Persona).where(Persona.user_id == user.id)).all()
    return [_fmt(p) for p in ps]


@router.get("/{pid}")
def get_persona(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    return _fmt(p)


@router.patch("/{pid}")
def update_persona(pid: int, body: PersonaUpdate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    for field, val in body.dict(exclude_none=True).items():
        if field == "signature_situations":
            setattr(p, field, json.dumps(val))
        else:
            setattr(p, field, val)
    session.add(p); session.commit()
    return _fmt(p)


@router.delete("/{pid}")
def delete_persona(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = session.get(Persona, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Persona not found")
    session.delete(p); session.commit()
    return {"deleted": pid}


def _fmt(p: Persona) -> dict:
    return {
        "persona_id":   p.id,
        "name":         p.name,
        "niche":        p.niche,
        "audience":     p.audience,
        "voice_tone":   p.voice_tone,
        "lora_style":   p.lora_style,
        "signature_situations": json.loads(p.signature_situations or "[]"),
        "recurring_prop": p.recurring_prop,
        "avatar_color": p.avatar_color,
        "created_at":   p.created_at,
    }
