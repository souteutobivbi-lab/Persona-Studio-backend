"""
api/db.py
SQLite database with SQLModel. Auto-creates tables on startup.
"""
from __future__ import annotations
import os
from datetime import datetime
from typing import Optional, List
from sqlmodel import Field, SQLModel, Session, create_engine, select, JSON, Column
import json

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./mediahouz.db")
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)


# ── MODELS ──────────────────────────────────────────────────────────────────

class User(SQLModel, table=True):
    id:           Optional[int] = Field(default=None, primary_key=True)
    email:        str            = Field(unique=True, index=True)
    hashed_pw:    str
    display_name: str            = ""
    credits:      int            = 10          # free tier starts with 10
    plan:         str            = "starter"   # starter | creator | agency
    created_at:   datetime       = Field(default_factory=datetime.utcnow)


class Persona(SQLModel, table=True):
    id:           Optional[int] = Field(default=None, primary_key=True)
    user_id:      int            = Field(index=True)
    name:         str
    niche:        str
    audience:     str
    voice_tone:   str
    lora_style:   str            = "Cinematic Gold"
    lora_ref_imgs: str           = "[]"   # JSON list of uploaded image paths
    signature_situations: str   = "[]"   # JSON list
    recurring_prop: str         = ""
    avatar_color: str           = "linear-gradient(135deg,#9b59b6,#6c3483)"
    created_at:   datetime       = Field(default_factory=datetime.utcnow)


class Script(SQLModel, table=True):
    id:           Optional[int] = Field(default=None, primary_key=True)
    user_id:      int            = Field(index=True)
    persona_id:   Optional[int] = None
    name:         str
    niche:        str
    mode:         str            = "cinematic"   # cinematic | narrative_comedy
    scenes_json:  str            = "[]"          # JSON scene list
    skill_sheet:  str            = ""            # name of skill sheet used
    created_at:   datetime       = Field(default_factory=datetime.utcnow)
    updated_at:   datetime       = Field(default_factory=datetime.utcnow)


class Video(SQLModel, table=True):
    id:           Optional[int] = Field(default=None, primary_key=True)
    user_id:      int            = Field(index=True)
    script_id:    Optional[int] = None
    persona_id:   Optional[int] = None
    title:        str
    niche:        str
    model:        str            = "kling-v3"
    visual_style: str            = "Cinematic Gold"
    aspect_ratio: str            = "9:16"
    status:       str            = "pending"     # pending | generating | done | failed
    progress:     int            = 0             # 0-100
    current_scene: int           = 0
    total_scenes:  int           = 4
    output_path:  Optional[str] = None
    duration_sec: Optional[int] = None
    error:        Optional[str] = None
    credits_used: int            = 0
    created_at:   datetime       = Field(default_factory=datetime.utcnow)
    finished_at:  Optional[datetime] = None


class Template(SQLModel, table=True):
    id:           Optional[int] = Field(default=None, primary_key=True)
    name:         str
    niche:        str
    description:  str
    skill_sheet:  str            # filename in skill_sheets/ directory
    emoji:        str            = "🎬"
    is_featured:  bool           = False
    sort_order:   int            = 0


# ── HELPERS ─────────────────────────────────────────────────────────────────

def create_db():
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session


def seed_templates(session: Session):
    """Insert default templates if the table is empty."""
    if session.exec(select(Template)).first():
        return
    defaults = [
        Template(name="Luxury Mansion",    niche="Real Estate",  description="Cinematic driveway approach, showpiece interior, master suite, outdoor infinity pool.", skill_sheet="luxury_mansion_skill_sheet.txt",    emoji="🏛️", is_featured=True, sort_order=1),
        Template(name="Beachfront Villa",  niche="Real Estate",  description="Coastal arrival, ocean-front living room, master with sea view, private beach terrace.", skill_sheet="luxury_mansion_skill_sheet.txt",   emoji="🌊", sort_order=2),
        Template(name="City Penthouse",    niche="Real Estate",  description="Urban skyline arrival, open-plan living, floor-to-ceiling glass, rooftop at dusk.", skill_sheet="luxury_mansion_skill_sheet.txt",        emoji="🏙️", sort_order=3),
        Template(name="Relatable Comedy",  niche="Comedy",       description="Setup → Attempt → Turn → Deadpan punchline. The gym bag. The unopened book.", skill_sheet="relatable_comedy_skill_sheet.txt",         emoji="😂", is_featured=True, sort_order=4),
        Template(name="Vivienne — Self Worth", niche="Motivation", description="Relationships, self-worth and motivation for the woman choosing herself.", skill_sheet="vivienne_skill_sheet.txt",                   emoji="💫", sort_order=5),
        Template(name="Travel Destination", niche="Travel",      description="Cinematic arrival, iconic landmark, hidden local scene, golden hour wide.", skill_sheet="luxury_mansion_skill_sheet.txt",               emoji="✈️", sort_order=6),
        Template(name="Fitness Discipline", niche="Fitness",     description="Early rise, the work, the discipline gap, earned rest.", skill_sheet="luxury_mansion_skill_sheet.txt",                                  emoji="💪", sort_order=7),
        Template(name="Fine Dining Scene",  niche="Food",        description="Arrival, table composition, the dish, the moment of quiet satisfaction.", skill_sheet="luxury_mansion_skill_sheet.txt",                 emoji="🍽️", sort_order=8),
    ]
    for t in defaults:
        session.add(t)
    session.commit()
