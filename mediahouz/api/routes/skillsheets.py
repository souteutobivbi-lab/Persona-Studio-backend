"""api/routes/skillsheets.py — Skill sheet CRUD"""
from __future__ import annotations
import datetime
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlmodel import Session, select
from ..db import SkillSheet, Persona, get_session
from ..auth import get_current_user

router = APIRouter(prefix="/api/skillsheets", tags=["skillsheets"])

@router.get("")
def list_skillsheets(user=Depends(get_current_user), session: Session = Depends(get_session)):
    system = session.exec(select(SkillSheet).where(SkillSheet.user_id == None)).all()
    mine   = session.exec(select(SkillSheet).where(SkillSheet.user_id == user.id)).all()
    return {"system": system, "mine": mine}

@router.post("")
async def create_skillsheet(
    name:       str           = Form(...),
    niche:      str           = Form(""),
    emoji:      str           = Form("🎬"),
    content:    str           = Form(""),
    persona_id: Optional[int] = Form(None),
    file:       UploadFile    = File(None),
    user=Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if file and file.filename:
        raw     = await file.read()
        content = raw.decode("utf-8", errors="ignore")
    now = datetime.datetime.utcnow()
    sheet = SkillSheet(user_id=user.id, name=name, niche=niche, emoji=emoji,
                       content=content, is_template=False, created_at=now, updated_at=now)
    session.add(sheet)
    session.commit()
    session.refresh(sheet)
    if persona_id:
        p = session.get(Persona, persona_id)
        if p and p.user_id == user.id:
            p.skillsheet_id = sheet.id
            session.add(p); session.commit()
    return sheet

@router.get("/{sheet_id}")
def get_skillsheet(sheet_id: int, user=Depends(get_current_user), session: Session = Depends(get_session)):
    sheet = session.get(SkillSheet, sheet_id)
    if not sheet: raise HTTPException(404, "Not found")
    if sheet.user_id is not None and sheet.user_id != user.id: raise HTTPException(403, "Forbidden")
    return sheet

@router.put("/{sheet_id}")
async def update_skillsheet(
    sheet_id: int,
    name:    Optional[str] = Form(None),
    content: Optional[str] = Form(None),
    file:    UploadFile     = File(None),
    user=Depends(get_current_user),
    session: Session = Depends(get_session),
):
    sheet = session.get(SkillSheet, sheet_id)
    if not sheet or sheet.user_id != user.id: raise HTTPException(404, "Not found")
    if name: sheet.name = name
    if file and file.filename:
        raw = await file.read(); sheet.content = raw.decode("utf-8", errors="ignore")
    elif content is not None:
        sheet.content = content
    sheet.updated_at = datetime.datetime.utcnow(); sheet.is_template = False
    session.add(sheet); session.commit(); session.refresh(sheet)
    return sheet

@router.post("/{sheet_id}/link/{persona_id}")
def link_to_persona(sheet_id: int, persona_id: int,
                    user=Depends(get_current_user), session: Session = Depends(get_session)):
    sheet = session.get(SkillSheet, sheet_id)
    if not sheet or sheet.user_id != user.id: raise HTTPException(404, "Skill sheet not found")
    p = session.get(Persona, persona_id)
    if not p or p.user_id != user.id: raise HTTPException(404, "Persona not found")
    p.skillsheet_id = sheet_id
    session.add(p); session.commit()
    return {"ok": True}