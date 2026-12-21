# LeviTube

LeviTube is a free, offline-first Windows desktop application for semi-automatic faceless YouTube video production (Shorts 9:16 and Long-Form 16:9), powered by local AI (Ollama), local TTS, FFmpeg, and open-license media.

## Prerequisites

- **Python 3.10+**
- **Node.js 18+ and npm**
- **FFmpeg** on `PATH` (for video rendering in Phase 6)
- **Ollama** running locally on `http://127.0.0.1:11434` (for local AI script generation in Phase 2+)

## One-Step Setup & Launch

**Windows**
```bat
setup.bat
start.bat
```

**Linux / macOS**
```bash
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

## Architecture

- `backend/` — Python FastAPI server (`http://127.0.0.1:8765`), SQLite database (`data/levitube.db`), hardware detection (`psutil`), and modular pipeline engines (`app/modules/`).
- `desktop/` — Electron + React + TypeScript desktop interface (dark-first UI).
- `projects/<project_id>/` — Predictable per-project workspace folders: `research/`, `scripts/`, `audio/`, `media/`, `captions/`, `thumbnails/`, `renders/`, `exports/`.

## Running Tests

```bash
cd backend
.venv/bin/python -m pytest -v
```

```bash
cd desktop
npm run typecheck
npm run build
```

## Roadmap Status

- **Phase 1: Foundation** — Repository structure, FastAPI backend, SQLite schema, hardware detection, Electron + React desktop app, health check & project CRUD. (Complete)
- **Phase 2: Research and AI** — Online research, source extraction, Ollama integration, script generation. (Next)
- **Phase 3: Script review** — Script editor, source references, section regeneration, approval gate.
- **Phase 4–8** — Local TTS narration, free media sourcing, FFmpeg rendering + captions, thumbnail/metadata export, packaging.
