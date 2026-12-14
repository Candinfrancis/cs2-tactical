# CS2 Tactical Copilot — Initial Project Audit (TASK-00)

- **Date:** 2026-12-14
- **Repository:** `C:\pessoal\cs2-tactical`
- **Branch:** `main` (synced with `origin/main` at commit `7431080`)

## 1. Current Stack & Runtime Ports
- **Backend:** Python 3.14.0, FastAPI, Uvicorn (`127.0.0.1:18420`), Pydantic v2, `httpx`, `demoparser2 0.42.2` (Rust-backed).
- **Database:** SQLite (`data/copilot.db`) in `WAL` journal mode with `PRAGMA foreign_keys = ON`.
- **Frontend:** React 18, TypeScript 5.6, Vite 6.4 (`127.0.0.1:15173`), Tailwind CSS 3.4, Yarn.

## 2. Codebase Inventory
- **Backend (`backend/app/`):**
  - Core: `main.py`, `config.py`, `db.py`, `models.py`, `ws.py`, `seed.py`.
  - Routers: `maps.py`, `lineups.py`, `stats.py`, `live.py`, `intel.py`.
  - Services: `economy.py`, `command_resolver.py`, `faceit_client.py`, `demo_parser.py`, `demo_watcher.py`, `ai_provider.py`, `post_match.py`.
  - Tests: `backend/tests/test_api.py` (7 automated tests).
- **Frontend (`frontend/src/`):**
  - Entry & API: `main.tsx`, `App.tsx`, `api.ts`, `types.ts`, `hooks/useCopilotSocket.ts`.
  - Components: `TopBar.tsx`, `TacticalRadar.tsx`, `MapFloorplanSvg.tsx`, `LineupViewer.tsx`, `EconomyPanel.tsx`, `PostMatchCoach.tsx`.
  - Assets: 7 CS2 radar PNGs in `frontend/public/radars/` + 212 local lineup screenshots in `data/lineups/`.
- **Data & Scripts:**
  - `data/maps/`: `maps_registry.json`, `mirage.json`, `inferno.json`, `dust2.json`, `ancient.json`, `anubis.json`, `nuke.json`.
  - `data/pro_meta.json`: 14 competitive benchmarks across 6 maps.
  - `scripts/gamestate_integration_copilot.cfg`: Official Valve CS2 GSI webhook template.

## 3. Database Baseline (`data/copilot.db`)
- **Journal Mode:** `wal`
- **Tables & Row Counts:**
  - `maps`: 7
  - `callouts`: 94
  - `lineups`: 75
  - `pro_meta_benchmarks`: 14
  - `matches`: 0
  - `player_weapon_stats`: 0
  - `player_zone_stats`: 0
  - `utility_efficiency`: 0
- **Existing Indexes:** `idx_callouts_map_id`, `idx_callouts_name_en`, `idx_lineups_map_side_type`, `idx_pro_meta_map_side`, `idx_zone_stats_map`.

## 4. Verification Baseline
- **Backend Tests (`pytest -v`):** `7 passed in 0.97s`.
- **Frontend Type Check & Build (`tsc -b && vite build`):** Passed with 0 errors (`dist/assets/index-B3O3fV8T.js` 227.12 kB, `index-DfsiLunN.css` 30.73 kB).

## 5. Security & CS2 External Isolation Audit
- **External-only architecture verified:** No process memory reads, no DLL injection, no in-game overlays, no input automation.
- **Secrets isolation verified:** No API keys in `frontend/src/`; all secrets loaded via backend `.env` (`pydantic-settings`).
- **Compliance note:** Avoid claiming official FACEIT AC / VAC certification in UI/docs; describe accurately as external GSI & post-match demo analysis.

## 6. Identified Gaps & Technical Debt (Addressed in Roadmap)
1. **Architecture docs missing** → Addressed in `TASK-01`.
2. **No versioned DB migration runner (`schema_migrations`)** and missing indexes on `matches` / `lineups(from_callout, to_callout)` → Addressed in `TASK-02`.
3. **No structured logging or centralized exception handling middleware** → Addressed in `TASK-03`.
4. **Demo parsing endpoints execute synchronously in request handlers** instead of an async background job queue with job status tracking → Addressed in `TASK-04`.
5. **WebSocket reconnection uses fixed 2.5s delay** without exponential backoff or state snapshot on reconnect → Addressed in `TASK-05`.
6. **Analytics engine** currently extracts only basic kill/grenade counts from `.dem` files; needs normalized event tables, round-by-round breakdown, opening duels, trades, clutches, and full performance dashboard → Addressed in `TASK-06` through `TASK-18`.
7. **Test artifact cleanup:** `test_lineups_crud_and_filters` writes a temporary PNG into `data/lineups/mirage/` and should use `tmp_path` or clean up automatically.
