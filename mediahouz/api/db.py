"""
api/db.py
Database setup. Uses Supabase Postgres in production, SQLite locally.

Priority order for connection:
  1. DATABASE_URL env var (explicit, overrides everything)
  2. SUPABASE_URL + SUPABASE_DB_PASSWORD  â†’ constructs Postgres URI automatically
  3. sqlite:///./mediahouz.db             â†’ local dev fallback
"""
from __future__ import annotations
import os
from datetime import datetime
from typing import Optional
from sqlmodel import Field, SQLModel, Session, create_engine, select
import json


def _build_database_url() -> str:
    # 1. Explicit DATABASE_URL wins
    if url := os.getenv("DATABASE_URL"):
        # SQLAlchemy needs postgresql:// not postgres://
        return url.replace("postgres://", "postgresql://", 1)

    # 2. Construct from Supabase vars
    supabase_url = os.getenv("SUPABASE_URL", "")          # e.g. https://abcdef.supabase.co
    db_password  = os.getenv("SUPABASE_DB_PASSWORD", "")  # Supabase dashboard â†’ Settings â†’ Database

    if supabase_url and db_password:
        # Extract project ref from URL: https://[ref].supabase.co
        ref = supabase_url.replace("https://", "").split(".")[0]
        return f"postgresql://postgres:{db_password}@db.{ref}.supabase.co:5432/postgres"

    # 3. Local SQLite fallback
    return "sqlite:///./mediahouz.db"


DATABASE_URL = _build_database_url()

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)


# â”€â”€ MODELS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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
    lora_weights_url: str        = ""     # Replicate model ID, e.g. "user/model-name:version" or "user/model-name"
    lora_ref_imgs: str           = "[]"   # JSON list of uploaded image paths
    ref_image_urls: str          = "[]"   # JSON list of R2 URLs for character reference images
    character_sheet_job_id: Optional[str] = None  # Higgsfield AI Influencer job id
    character_sheet_status: str  = "none" # none | preparing | ready | failed
    character_description: str  = ""     # GPT-4o Vision description of face+body
    elevenlabs_voice_id:  str   = ""     # ElevenLabs voice id for this persona
    lora_training_id:     str   = ""     # Replicate training job id
    lora_training_status: str   = "none" # none | training | ready | failed
    lora_trigger_word:    str   = ""     # trigger token used when training
    lora_trigger_word:    str   = ""     # trigger token used when training
    signature_situations: str   = "[]"   # JSON list
    recurring_prop: str         = ""
    skillsheet_id: Optional[int] = None
    avatar_color:          str           = "linear-gradient(135deg,#9b59b6,#6c3483)"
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


class SkillSheet(SQLModel, table=True):
    """
    A skill sheet defines a niche's character, visual style, scene structure
    and voiceover tone. System templates (user_id=None) ship with the product.
    Users can clone and customise any template to make it their own.
    """
    id:          Optional[int] = Field(default=None, primary_key=True)
    user_id:     Optional[int] = Field(default=None, index=True)  # None = system template
    name:        str
    niche:       str
    emoji:       str            = "ðŸŽ¬"
    content:     str            = ""   # the full skill sheet text
    is_template: bool           = True  # False once a user has customised it
    created_at:  datetime       = Field(default_factory=datetime.utcnow)
    updated_at:  datetime       = Field(default_factory=datetime.utcnow)


class Template(SQLModel, table=True):
    id:           Optional[int] = Field(default=None, primary_key=True)
    name:         str
    niche:        str
    description:  str
    skill_sheet:  str            # filename in skill_sheets/ directory
    emoji:        str            = "ðŸŽ¬"
    is_featured:  bool           = False
    sort_order:   int            = 0


# â”€â”€ HELPERS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def create_db():
    SQLModel.metadata.create_all(engine)
    # Safe column migrations — ignored if column already exists
    from sqlalchemy import text
    with engine.begin() as conn:
        for col_sql in [
            "ALTER TABLE persona ADD COLUMN lora_trigger_word VARCHAR DEFAULT ''",
        ]:
            try:
                conn.execute(text(col_sql))
            except Exception:
                pass


def get_session():
    with Session(engine) as session:
        yield session


def seed_skill_sheets(session: Session):
    """Insert system skill sheet templates if the table is empty of system templates."""
    if session.exec(select(SkillSheet).where(SkillSheet.user_id == None)).first():
        return

    system_sheets = [
        SkillSheet(
            name="Luxury Real Estate â€” Victoria",
            niche="Luxury Real Estate",
            emoji="ðŸ›ï¸",
            content="""# Luxury Real Estate â€” Victoria Sterling

## Character
victoria_sterling, sophisticated British woman aged 52, dark brown hair slicked back, warm brown skin, dark eyes, diamond necklace, silver watch, elegant camel luxury coat

## LoRA trigger word
victoria_sterling

## Visual style
Cinematic, golden hour lighting, luxury aesthetic, 35mm film look, rich warm tones

## Scene structure
- Hook (4s): Victoria stands confidently in [luxury property exterior or grand entrance], direct to camera, calm authority
- Core (8s): Victoria walks slowly through [principal room â€” living room, kitchen or master suite], observing with quiet authority, slightly turned
- CTA (6s): Victoria faces camera directly, slight knowing smile, final message delivered with conviction

## Setting suggestions
Grand entrance hall, double-height living room, chef's kitchen, master suite with floor-to-ceiling windows, roof terrace at dusk, driveway of a stately property

## Voiceover tone
Warm, authoritative, British-accented. Speaks slowly and deliberately. Pauses carry weight.
Short sentences. Never rushed. Aspirational without being boastful.

## Example hooks
- "Most people walk past the best deal of their lives without noticing."
- "This isn't just a property. This is a statement."
- "They said the market was difficult. They were wrong."
""",
        ),
        SkillSheet(
            name="Fitness & Discipline",
            niche="Fitness & Motivation",
            emoji="ðŸ’ª",
            content="""# Fitness & Discipline

## Character
athletic person in premium workout wear, determined expression, strong posture, natural gym lighting or outdoor training setting

## LoRA trigger word
(set when you train your persona's LoRA)

## Visual style
High contrast, cool tones, clean minimal aesthetic, strong directional light, editorial fitness

## Scene structure
- Hook (4s): Character in starting position â€” pre-workout, early morning, lacing shoes or chalking hands. Direct to camera.
- Core (8s): Character mid-movement or mid-set, fully committed. Sweat, effort, real work.
- CTA (6s): Character at rest post-effort, calm and grounded. Speaks with earned authority.

## Setting suggestions
Empty gym before anyone else arrives, outdoor track at sunrise, home garage gym, rooftop with city skyline, minimalist studio

## Voiceover tone
Direct. Earned. No hype. Speaks to the person who hasn't started yet.
Short punchy sentences. First person. Present tense.

## Example hooks
- "5am. No one's watching. That's the point."
- "The gap between who you are and who you want to be is called discipline."
- "Nobody regrets the workout. Nobody."
""",
        ),
        SkillSheet(
            name="Travel & Lifestyle",
            niche="Travel & Lifestyle",
            emoji="âœˆï¸",
            content="""# Travel & Lifestyle

## Character
well-travelled person, relaxed confidence, effortlessly stylish, luggage or local setting, natural light

## LoRA trigger word
(set when you train your persona's LoRA)

## Visual style
Warm natural tones, travel editorial, golden hour, wide establishing shots, intimate close details

## Scene structure
- Hook (4s): Arrival moment â€” stepping off, looking out from a viewpoint, or first glimpse of an iconic location. Wonder, not performance.
- Core (8s): Exploring a local scene â€” market stall, cobbled street, cafÃ© terrace, viewpoint. Unhurried.
- CTA (6s): Character in a beautiful setting, speaking directly. The personal reflection or recommendation.

## Setting suggestions
Airport arrivals, ancient city streets, rooftop bar at dusk, local market, coastal cliffside, boutique hotel terrace, train window view

## Voiceover tone
Curious, warm, personal. First person observations. Shares the feeling not just the facts.
Conversational. Like texting a close friend what they absolutely must do.

## Example hooks
- "I almost didn't book this trip. I will never make that mistake again."
- "Everyone goes to Paris. Almost nobody goes here."
- "This is the view they don't show you on the postcards."
""",
        ),
        SkillSheet(
            name="Business & Mindset",
            niche="Business & Mindset",
            emoji="ðŸ“ˆ",
            content="""# Business & Mindset

## Character
sharp, composed professional, clean minimal clothing, confident posture, office or urban setting

## LoRA trigger word
(set when you train your persona's LoRA)

## Visual style
Clean editorial, neutral tones, architectural backgrounds, deliberate framing, professional but not corporate

## Scene structure
- Hook (4s): Character at desk, in meeting room, or walking purposefully through city. Stops. Looks at camera. The setup.
- Core (8s): Character in their element â€” presenting an idea, working, or in a moment of clarity. The payoff.
- CTA (6s): Character direct to camera. The lesson, the challenge, the invitation to act.

## Setting suggestions
Minimal modern office, floor-to-ceiling window with city view, rooftop terrace, hotel lobby, coffee shop corner, clean white workspace

## Voiceover tone
Clear. Confident. No filler. Challenges assumptions. Respects the viewer's intelligence.
Gets to the point in the first three words.

## Example hooks
- "Here is the thing nobody tells you about scaling."
- "I turned down a Â£2 million deal last week. Here is why."
- "Stop optimising. Start deciding."
""",
        ),
        SkillSheet(
            name="Food & Dining",
            niche="Food & Dining",
            emoji="ðŸ½ï¸",
            content="""# Food & Dining

## Character
warm, discerning food personality, relaxed elegance, often in restaurant or home kitchen setting

## LoRA trigger word
(set when you train your persona's LoRA)

## Visual style
Warm rich tones, candlelight or natural window light, close texture shots, editorial food photography aesthetic

## Scene structure
- Hook (4s): Arrival at a table, first look at a dish, or the moment something comes out of the oven. The anticipation.
- Core (8s): The dish up close â€” steam, texture, colour. Character interacting with the food or the setting.
- CTA (6s): Character looks up from the plate. The verdict. The recommendation.

## Setting suggestions
Intimate restaurant table with candlelight, open kitchen pass, marble kitchen counter at home, outdoor terrace dining, local market stall

## Voiceover tone
Sensory, specific, enthusiastic without being breathless. Names ingredients and techniques.
Makes the viewer hungry. Personal and specific â€” not generic food content.

## Example hooks
- "I have eaten in 40 countries. This is the best thing I have ever put in my mouth."
- "They have been making this for 90 years. One family. One recipe."
- "You are one phone call away from the best meal of your life."
""",
        ),
        SkillSheet(
            name="Relatable Comedy",
            niche="Comedy",
            emoji="ðŸ˜‚",
            content="""# Relatable Comedy

## Character
everyday person in ordinary setting, deadpan expression, timing is everything, minimal movement

## LoRA trigger word
(set when you train your persona's LoRA)

## Visual style
Clean natural light, ordinary domestic or public settings, nothing too polished â€” the realness is the joke

## Scene structure
- Hook (4s): The setup. Character in a recognisable situation. No punchline yet. The audience knows what's coming.
- Core (8s): The attempt. The realisation. The turn. Played completely straight.
- CTA (6s): The deadpan kicker. One look. Or one line. Then nothing. Let it land.

## Setting suggestions
Home sofa, kitchen mid-task, gym (failed), car (parked, thinking), office (Monday), supermarket

## Voiceover tone
Flat. Dry. Observational. Never announces the joke.
The less effort it sounds like, the funnier it lands.
One idea per video. Fully committed.

## Example hooks
- "I told myself I would go to the gym every day this week."
- "The book has been on my nightstand for eleven months."
- "I meal prepped on Sunday. For the first and final time."
""",
        ),
    ]

    for s in system_sheets:
        session.add(s)
    session.commit()


def seed_templates(session: Session):
    """Insert default templates if the table is empty."""
    if session.exec(select(Template)).first():
        return
    defaults = [
        Template(name="Luxury Mansion",    niche="Real Estate",  description="Cinematic driveway approach, showpiece interior, master suite, outdoor infinity pool.", skill_sheet="luxury_mansion_skill_sheet.txt",    emoji="ðŸ›ï¸", is_featured=True, sort_order=1),
        Template(name="Beachfront Villa",  niche="Real Estate",  description="Coastal arrival, ocean-front living room, master with sea view, private beach terrace.", skill_sheet="luxury_mansion_skill_sheet.txt",   emoji="ðŸŒŠ", sort_order=2),
        Template(name="City Penthouse",    niche="Real Estate",  description="Urban skyline arrival, open-plan living, floor-to-ceiling glass, rooftop at dusk.", skill_sheet="luxury_mansion_skill_sheet.txt",        emoji="ðŸ™ï¸", sort_order=3),
        Template(name="Relatable Comedy",  niche="Comedy",       description="Setup â†’ Attempt â†’ Turn â†’ Deadpan punchline. The gym bag. The unopened book.", skill_sheet="relatable_comedy_skill_sheet.txt",         emoji="ðŸ˜‚", is_featured=True, sort_order=4),
        Template(name="Vivienne â€” Self Worth", niche="Motivation", description="Relationships, self-worth and motivation for the woman choosing herself.", skill_sheet="vivienne_skill_sheet.txt",                   emoji="ðŸ’«", sort_order=5),
        Template(name="Travel Destination", niche="Travel",      description="Cinematic arrival, iconic landmark, hidden local scene, golden hour wide.", skill_sheet="luxury_mansion_skill_sheet.txt",               emoji="âœˆï¸", sort_order=6),
        Template(name="Fitness Discipline", niche="Fitness",     description="Early rise, the work, the discipline gap, earned rest.", skill_sheet="luxury_mansion_skill_sheet.txt",                                  emoji="ðŸ’ª", sort_order=7),
        Template(name="Fine Dining Scene",  niche="Food",        description="Arrival, table composition, the dish, the moment of quiet satisfaction.", skill_sheet="luxury_mansion_skill_sheet.txt",                 emoji="ðŸ½ï¸", sort_order=8),
    ]
    for t in defaults:
        session.add(t)
    session.commit()
