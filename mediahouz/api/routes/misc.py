"""
api/routes/misc.py
Templates, models list, user settings.
"""
from __future__ import annotations
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..db import Template, User, get_session
from ..auth import get_current_user

router = APIRouter(tags=["misc"])

PIPELINE_ROOT = Path(os.getenv("PIPELINE_ROOT", Path(__file__).parents[3]))

# ── TEMPLATES ────────────────────────────────────────────────────────────────

@router.get("/api/templates")
def list_templates(session: Session = Depends(get_session)):
    templates = session.exec(select(Template).order_by(Template.sort_order)).all()
    return [
        {
            "template_id": t.id,
            "name":        t.name,
            "niche":       t.niche,
            "description": t.description,
            "skill_sheet": t.skill_sheet,
            "emoji":       t.emoji,
            "is_featured": t.is_featured,
        }
        for t in templates
    ]


# ── MODELS ───────────────────────────────────────────────────────────────────

MODEL_REGISTRY = {
    "minimax-h3-lite":   {"name": "MiniMax H3 Lite",      "tier": "fast",     "price_per_sec": 0.025, "max_duration": 6,  "has_audio": False, "badge": "50% off"},
    "minimax-turbo":     {"name": "MiniMax H3 Max Turbo", "tier": "fast",     "price_per_sec": 0.04,  "max_duration": 6,  "has_audio": False, "badge": "50% off"},
    "minimax-h3":        {"name": "MiniMax H3 Max",       "tier": "balanced", "price_per_sec": 0.08,  "max_duration": 6,  "has_audio": False},
    "seedance":          {"name": "Seedance 2.5",          "tier": "balanced", "price_per_sec": 0.05,  "max_duration": 6,  "has_audio": False},
    "kling-v3":          {"name": "Kling v3 Pro",          "tier": "balanced", "price_per_sec": 0.08,  "max_duration": 6,  "has_audio": False},
    "veo-3.1":           {"name": "Veo 3.1",               "tier": "premium",  "price_per_sec": 0.40,  "max_duration": 8,  "has_audio": True},
    "veo-3.1-lite":      {"name": "Veo 3.1 Lite",          "tier": "premium",  "price_per_sec": 0.05,  "max_duration": 8,  "has_audio": True},
    "wan-3.0":           {"name": "Wan 3.0",               "tier": "premium",  "price_per_sec": 0.20,  "max_duration": 30, "has_audio": False},
    "runway-gen4":       {"name": "Runway Gen-4.5",        "tier": "premium",  "price_per_sec": 0.07,  "max_duration": 10, "has_audio": False},
    "luma-ray3":         {"name": "Luma Ray 3.2",          "tier": "premium",  "price_per_sec": 0.08,  "max_duration": 20, "has_audio": False},
}

@router.get("/api/models")
def list_models():
    return [{"model_id": k, **v} for k, v in MODEL_REGISTRY.items()]


@router.get("/api/models/{model_id}/estimate")
def estimate_cost(model_id: str, scenes: int = 4, seconds: int = 5):
    if model_id not in MODEL_REGISTRY:
        raise HTTPException(404, "Model not found")
    pps = MODEL_REGISTRY[model_id]["price_per_sec"]
    total_usd = round(pps * seconds * scenes, 2)
    credits   = max(1, round(total_usd / 0.01))
    return {"model_id": model_id, "total_usd": total_usd, "credits": credits, "scenes": scenes, "seconds_per_scene": seconds}


# ── USER SETTINGS ────────────────────────────────────────────────────────────

class SettingsUpdate(BaseModel):
    display_name:  Optional[str] = None
    default_model: Optional[str] = None


@router.patch("/api/settings")
def update_settings(body: SettingsUpdate, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    if body.display_name is not None:
        user.display_name = body.display_name
    session.add(user); session.commit()
    return {"updated": True}


# ── HEALTH ────────────────────────────────────────────────────────────────────

@router.get("/health")
def health():
    return {"status": "ok", "version": "1.0.0"}
