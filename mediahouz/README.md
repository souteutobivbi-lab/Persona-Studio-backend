# MediaHouz

AI-powered short-form video platform. Cinematic persona-driven content at scale.

## Stack

| Layer | Tech |
|-------|------|
| Backend API | FastAPI + SQLModel + SQLite |
| Auth | JWT (python-jose) + bcrypt (passlib) |
| Video generation | Existing Python pipeline (FAL / Runway / Luma / Veo) |
| Frontend | React 18 + Vite + Zustand + React Router v6 |
| Deployment | Railway (or local) |

---

## Local setup

### 1. Backend

```bash
# From the mediahouz/ directory
pip install -r api/requirements.txt

# Copy and edit your env file
copy .env.example .env
# Edit .env — set PIPELINE_ROOT, FAL_KEY, etc.

# Start the API
uvicorn api.main:app --reload --port 8000
# → http://localhost:8000
# → http://localhost:8000/docs  (Swagger UI)
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
# → http://localhost:5173
```

### 3. Quick start (Windows)

Double-click `start.bat` to open both servers in separate terminal windows.

---

## Project structure

```
mediahouz/
├── api/
│   ├── __init__.py
│   ├── main.py          ← FastAPI app, CORS, routers, startup
│   ├── db.py            ← SQLModel schema (User, Persona, Script, Video, Template)
│   ├── auth.py          ← JWT helpers, password hashing
│   ├── requirements.txt
│   └── routes/
│       ├── auth.py      ← POST /api/auth/register|login, GET /api/auth/me
│       ├── videos.py    ← POST /api/videos, GET status/list/delete
│       ├── scripts.py   ← POST generate|save, GET list/get, PATCH, DELETE
│       ├── personas.py  ← Full CRUD /api/personas
│       └── misc.py      ← /api/templates, /api/models, /api/settings, /health
├── frontend/
│   ├── package.json
│   ├── vite.config.js   ← dev proxy → :8000
│   ├── index.html
│   └── src/
│       ├── main.jsx
│       ├── App.jsx      ← Router, RequireAuth
│       ├── index.css    ← Design tokens, global reset
│       ├── api/
│       │   └── client.js    ← All API calls with JWT auth
│       ├── store/
│       │   ├── auth.js      ← Zustand auth store
│       │   └── app.js       ← Theme store
│       ├── components/
│       │   ├── AppShell.jsx ← Sidebar + Outlet
│       │   └── AppShell.css
│       └── pages/
│           ├── Landing.jsx  ← Public marketing page
│           ├── Login.jsx
│           ├── Register.jsx
│           ├── Dashboard.jsx
│           ├── Videos.jsx   ← Real-time polling
│           ├── Scripts.jsx
│           ├── Personas.jsx ← 5-step wizard
│           ├── Templates.jsx
│           ├── Styles.jsx   ← LoRA visual styles
│           ├── Create.jsx   ← 4-step create flow
│           └── Account.jsx
├── .env.example
├── .gitignore
├── railway.toml
├── Procfile
└── start.bat            ← Windows dev shortcut
```

---

## Environment variables

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | JWT signing key (generate with `python -c "import secrets; print(secrets.token_hex(32))"`) |
| `PIPELINE_ROOT` | Path to your existing Python pipeline repo |
| `DATABASE_URL` | SQLite (default) or Postgres for Railway |
| `FAL_KEY` | FAL.ai API key |
| `OPENAI_API_KEY` | OpenAI key (for GPT-based script writers) |
| `GROQ_API_KEY` | GROQ key (for fast script generation) |
| `ALLOWED_ORIGINS` | CORS origins (comma-separated) |

---

## Deploying to Railway

1. Push this directory to a GitHub repo
2. Create a new Railway project → "Deploy from GitHub"
3. Set environment variables in Railway dashboard (see `.env.example`)
4. For Postgres, add a Railway Postgres plugin and set `DATABASE_URL` to the connection string it provides
5. Railway auto-detects `railway.toml` and runs the build + start command

---

## API quick reference

```
POST   /api/auth/register        Register user
POST   /api/auth/login           Login (returns JWT)
GET    /api/auth/me              Current user

POST   /api/videos               Start video generation
GET    /api/videos               List all videos
GET    /api/videos/{id}/status   Poll status
DELETE /api/videos/{id}

POST   /api/scripts/generate     Generate script from skill sheet
POST   /api/scripts              Save script
GET    /api/scripts              List scripts
PATCH  /api/scripts/{id}
DELETE /api/scripts/{id}

POST   /api/personas             Create persona
GET    /api/personas             List personas
GET    /api/personas/{id}
PATCH  /api/personas/{id}
DELETE /api/personas/{id}

GET    /api/templates            List templates
GET    /api/models               List AI models
GET    /api/models/{id}/estimate Cost estimate
PATCH  /api/settings             Update profile

GET    /health                   Health check
```
