# CS2 Tactical Copilot

External CS2 Tactical, Lineup, Callout & Demo Stats Copilot designed for a **2nd monitor** (FACEIT-focused).

> **External-Only Architecture:**
> This application is 100% external and runs standalone on a 2nd monitor. It **never** reads `cs2.exe` process memory, **never** injects DLLs, **never** draws in-game overlays, and **never** automates inputs. Live round/economy integration uses only Valve's official **CS2 Game State Integration (GSI)** HTTP webhook and offline post-match `.dem` replay files.

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Initial Project Audit](docs/AUDIT.md)
- [Development Roadmap & Task Tracker](TASKS.md)

## Architecture & Stack

- **Backend:** Python 3.11+ (`FastAPI`, `WebSockets`, `Pydantic v2`, `SQLite` in WAL mode)
  - Future Phase 3: `demoparser2` (Rust-powered CS2 demo parser) & provider-agnostic AI (OpenAI / Anthropic / OpenRouter / Ollama).
- **Frontend (Phase 2):** React + TypeScript + Vite + Tailwind CSS (`yarn`), high-contrast dark mode for 2nd monitor.
- **Data:** Local SQLite database (`data/copilot.db`) + JSON map/callout seeds (`data/maps/`).

## Directory Structure

```text
cs2-tactical/
├── backend/          # FastAPI REST + WebSocket + GSI + Economy Engine
├── frontend/         # React + Tailwind 2nd-monitor UI (Phase 2)
├── data/
│   ├── maps/         # Seed JSONs for competitive maps, callouts (EN/PT), and lineups
│   ├── lineups/      # Reference screenshots (position, aim, result)
│   └── demos/        # Local FACEIT .dem files (gitignored)
└── scripts/          # Helper & seed scripts
```

## Quick Start

### 1. Backend (FastAPI + SQLite + WebSockets)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Seed SQLite database with competitive maps + Mirage & Inferno callouts/lineups
python -m app.seed

# Run FastAPI server
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 18420
```

Interactive API docs: `http://127.0.0.1:18420/docs`.

### 2. Frontend (2nd Monitor UI — React + Tailwind via Yarn)

```powershell
cd frontend
yarn install --cache-folder .\.yarn-cache
yarn dev
```

Open `http://127.0.0.1:15173` on your 2nd monitor (Vite proxies `/api`, `/ws`, and `/media` to `127.0.0.1:18420`).
