"""
api/main.py
MediaHouz FastAPI application entry point.
Run: uvicorn api.main:app --reload
"""
from __future__ import annotations
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from .db import create_db, engine, seed_templates
from .routes.auth     import router as auth_router
from .routes.videos   import router as videos_router
from .routes.scripts  import router as scripts_router
from .routes.personas import router as personas_router
from .routes.misc     import router as misc_router
from .routes.skillsheets import router as skillsheets_router

FRONTEND_DIR = Path(__file__).parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    create_db()
    with Session(engine) as session:
        seed_templates(session)
    yield
    # Shutdown (nothing to clean up)


app = FastAPI(
    title="MediaHouz API",
    version="1.0.0",
    lifespan=lifespan,
)

# â”€â”€ CORS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# In production, replace * with your Railway / Vercel domain
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# â”€â”€ ROUTERS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
app.include_router(auth_router)
app.include_router(videos_router)
app.include_router(scripts_router)
app.include_router(personas_router)
app.include_router(misc_router)
app.include_router(skillsheets_router)

# â”€â”€ SERVE REACT FRONTEND (production) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# In development, Vite dev server runs separately on :5173
# In production, `npm run build` outputs to frontend/dist â€” served here
# Serve compiled JS/CSS assets
from starlette.staticfiles import StaticFiles as _SF
_DIST = Path(__file__).parent.parent / "frontend" / "dist"
if (_DIST / "assets").exists():
    app.mount("/assets", _SF(directory=str(_DIST / "assets")), name="assets")

# SPA catch-all — React Router handles client-side paths
from fastapi.responses import FileResponse as _FR
@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str):
    idx = _DIST / "index.html"
    return _FR(str(idx)) if idx.exists() else __import__('fastapi').HTTPException(status_code=404)