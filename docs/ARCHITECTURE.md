# CS2 Tactical Copilot — System Architecture

## 1. Design Principles & External Isolation Boundary
CS2 Tactical Copilot is a standalone Windows desktop web application designed for a **second monitor**.

- **External-only boundary:** The application never reads `cs2.exe` process memory, never injects DLLs, never attaches debuggers, never draws in-game overlays, and never automates game inputs.
- **Official / post-match data sources only:**
  - Live match telemetry comes exclusively from Valve's official **CS2 Game State Integration (GSI)** HTTP webhook (`POST /api/gsi`).
  - Post-match analytics come from locally stored CS2/FACEIT/HLTV `.dem` replay files parsed offline with `demoparser2` (100% offline-first, no external match API keys required).
- **Standalone Windows isolation:** All runtime state, Python dependencies (`backend/.venv/`), Node dependencies (`frontend/node_modules/`), database (`data/copilot.db`), and media assets (`data/lineups/`) live strictly inside `C:\pessoal\cs2-tactical`.
- **Secrets isolation:** All AI provider keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `CS2_GSI_AUTH_TOKEN`) remain backend-only in `.env` and are never exposed to the frontend bundle.

## 2. High-Level Architecture

```mermaid
flowchart LR
    CS2["CS2 Game Client\n(Official GSI HTTP)"] -->|POST /api/gsi| API
    Demos["Local .dem / .dem.gz\n(data/demos & Watch Dir)"] -->|Auto-Watcher / Upload| Parser["Demo Parser\n(Rust demoparser2)"]
    FACEIT["FACEIT Data API v4\n(Optional)"] -->|HTTPS| Intel["Intel & Coaching\nServices"]
    LLM["AI Provider\n(OpenAI / OpenRouter / Anthropic / Ollama)"] <-->|Structured JSON| AI["AI Provider Service"]

    subgraph Backend["Backend (Python / FastAPI — 127.0.0.1:18420)"]
        API["REST Routers\n(maps, lineups, stats, live, intel)"]
        WS["WebSocket Hub\n(/ws/copilot)"]
        Econ["Economy & Tactical Engine"]
        Parser
        Intel
        AI
        DB[("SQLite WAL\ndata/copilot.db")]
        API --> DB
        Econ --> DB
        Parser --> DB
        Intel --> DB
        API --> WS
        API --> Econ
        Econ --> AI
    end

    subgraph Frontend["2nd Monitor Frontend (React + TS + Vite — 127.0.0.1:15173)"]
        HUD["In-Game HUD\n(Radar, Lineups, Freeze Time)"]
        Coach["Post-Match Coach\n(Demos & Coaching Report)"]
    end

    Frontend <-->|HTTP Proxy /api & /media| API
    Frontend <-->|WebSocket /ws/copilot| WS
```

## 3. Layer Responsibilities

### Backend (`backend/app/`)
| Module | Responsibility |
| :--- | :--- |
| `main.py` | FastAPI app factory, lifespan (DB init/migrations, seed check, background watcher), CORS, static media mount (`/media/lineups`). |
| `config.py` | Centralized `.env` configuration via `pydantic-settings` (ports `18420`/`15173`, DB path, GSI token, AI provider, demo watch dir). |
| `db.py` | SQLite connection manager (`WAL` mode, foreign keys ON), schema & migration execution. |
| `ws.py` | WebSocket `ConnectionManager` broadcasting live events to all connected 2nd-monitor clients. |
| `routers/maps.py` | Competitive maps registry, EN/PT callouts CRUD, search, and radar highlight broadcasts. |
| `routers/lineups.py` | Grenade lineups CRUD, multi-filter queries, image upload (`/images/{slot}`), and focus broadcasts. |
| `routers/stats.py` | Weapon stats, zone stats, utility efficiency, and Freeze Time economy recommendation endpoint. |
| `routers/live.py` | Official CS2 GSI webhook receiver (`POST /api/gsi`), quick PT/EN command resolver (`POST /api/command`), and `WS /ws/copilot`. |
| `routers/intel.py` | FACEIT Top Meta benchmarks, FACEIT Data API sync, demo listing/upload/parsing, AI status, Vision screenshot cataloger, and post-match coaching reports. |
| `services/economy.py` | Round-aware (Pistol, Last Round, Match Point, Loss Bonus) economy engine blending player stats + pro benchmarks. |
| `services/demo_parser.py` | Rust-backed `demoparser2` pipeline supporting `.dem` and `.dem.gz` in `player_profile` and `pro_benchmark` modes. |
| `services/demo_watcher.py` | Async background loop watching `data/demos/`, `data/demos/pro/`, and optional `DEMOS_WATCH_DIR`. |
| `services/ai_provider.py` | Provider-agnostic structured JSON client for OpenAI, OpenRouter, Anthropic, and Ollama. |

### Frontend (`frontend/src/`)
- **`TopBar.tsx`:** Map switcher (7 competitive maps), PT/EN quick command input, `HUD Jogo` / `Pós-Jogo` view toggle, `CT`/`TR` toggle, live WebSocket & GSI indicators.
- **`TacticalRadar.tsx`:** Official CS2 radar PNGs with dual modes (`Onde cai a Nade` with trajectory arrows & clickable origin/destination pins, and `Callouts` EN/PT inspector).
- **`LineupViewer.tsx`:** `1. Onde cai` → `2. De onde sai` flow, mouse-button SVG & throw-type HUD overlays, drag/drop & `Ctrl+V` screenshot upload, fullscreen Lightbox with `←`/`→` keyboard navigation.
- **`EconomyPanel.tsx`:** Match context (`Round`, `Score`, `Loss Bonus`), 1-click buy tiers, next-round minimum money projection, FACEIT Top Performers clickable smokes, and AI toggle.
- **`PostMatchCoach.tsx`:** Drag-and-drop `.dem`/`.dem.gz` analyzer (`Pro` vs `Personal`), FACEIT match sync, and 3-column coaching report (*O que está BEM*, *O que está MAL*, *Onde Melhorar*).

## 4. Key Runtime Flows
1. **Live Freeze Time (CS2 GSI → 2nd Monitor):** CS2 posts JSON to `POST /api/gsi` → `live.py` validates `auth.token`, computes round/score/loss bonus, runs `economy.py` (+ `pro_meta_benchmarks`), and broadcasts `GSI_UPDATE` over `WS /ws/copilot` → React HUD updates map, side, and buy recommendation instantaneously.
2. **Quick Command (Text → 2nd Monitor):** User enters `"smoke janela mirage"` → `POST /api/command` resolves map/utility/callout → broadcasts `COMMAND_RESULT` → Radar switches map, draws trajectory arrow, and opens the lineup.
3. **Post-Match Demo Analysis:** `.dem`/`.dem.gz` arrives in `data/demos/` (or uploaded via UI) → `demo_parser.py` parses with `demoparser2` → persists match/weapon/utility/benchmark stats in SQLite → `post_match.py` compares player metrics vs `pro_meta_benchmarks` (+ optional LLM coaching).

## 5. Ports & Networking
- **Backend FastAPI:** `127.0.0.1:18420` (loopback only).
- **Frontend Vite Dev:** `127.0.0.1:15173` (proxies `/api`, `/ws`, `/media` to `127.0.0.1:18420`).
