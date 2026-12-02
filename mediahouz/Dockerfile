# cache-bust: 1
# â”€â”€ Stage 1: build React frontend â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
FROM node:20.18-slim AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# â”€â”€ Stage 2: Python API + compiled frontend â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
FROM python:3.11-slim

# System deps (ffmpeg for video assembly, libpq for psycopg2)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libpq-dev \
    libpq5 \
    gcc \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps â€” install psycopg2-binary first to catch any issues early
COPY api/requirements.txt ./api/requirements.txt
RUN pip install --no-cache-dir psycopg2-binary && \
    pip install --no-cache-dir -r api/requirements.txt

# Copy API source
COPY api/ ./api/

# Copy pipeline script writers (skill_script_writer, comedy_script_writer)
COPY pipeline/ ./pipeline/

# Copy built frontend from Stage 1
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Expose port (Railway sets $PORT)
ENV PORT=8080
EXPOSE 8080

CMD uvicorn api.main:app --host 0.0.0.0 --port ${PORT}
