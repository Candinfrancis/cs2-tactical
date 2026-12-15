# CS2 Demo Coach AI (V2)

Assistente pessoal e offline-first para **Counter-Strike 2 (FACEIT / Premier)** focado exclusivamente em **análise pós-jogo de demos (`.dem` / `.dem.gz`), deteção automática de erros por ronda, comparação contra benchmarks de jogadores Pro e Coaching IA**.

## Segurança Anti-Cheat (FACEIT AC / VAC)
- **100% externo:** nunca lê memória do processo `cs2.exe`, nunca injeta DLLs, nunca cria overlays dentro do jogo e nunca automatiza inputs.
- Toda a análise é feita pós-jogo a partir de ficheiros `.dem` / `.dem.gz` locais.

## Stack & Portas
- **Backend:** Python 3.11+ (`FastAPI`, `WebSockets`, `demoparser2`, `sqlite3` WAL) — `http://127.0.0.1:18420`
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS (via `yarn`) — `http://127.0.0.1:15173`
- **IA (Opcional / Agnóstica):** Suporta OpenAI / Anthropic / OpenRouter / Ollama via `.env`, com motor determinístico offline sempre ativo quando sem API key.

## Fluxo Principal
1. **Minhas Demos (`data/demos/`):** Faz drag-and-drop de uma demo `.dem` / `.dem.gz` ou coloca na pasta. O backend extrai kills, mortes, danos, utilitários, blinds e coordenadas X/Y em background.
2. **Biblioteca Pro (`data/demos/pro/`):** Importa demos de jogadores de alto nível para atualizar automaticamente os benchmarks por mapa e lado (`pro_benchmarks_v2`).
3. **Dashboard Pessoal:** KPIs, evolução de ADR por partida e barras comparativas **Tu vs. Pros**.
4. **Coach IA & Detalhe da Demo:** Heatmap real de kills/mortes/utilitários no radar, lista de erros detetados por ronda (`WASTED_UTILITY`, `TEAM_FLASH`, `OPENING_DEATH`, `REPEATED_DEATH`, `ROUND_THROWN`), Gap Score em 5 pilares, análise estruturada em PT-PT e chat interativo sobre a partida.

## Arranque Rápido (Windows)
```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18420

# Frontend
yarn --cwd frontend dev
```

## Testes & Build
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
.\frontend\node_modules\.bin\tsc.cmd -b frontend
.\frontend\node_modules\.bin\vite.cmd build frontend
```
