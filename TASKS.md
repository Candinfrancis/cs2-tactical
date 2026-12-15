# CS2 Demo Coach AI — V2 Autonomous Development Plan

Repository: `C:\pessoal\cs2-tactical`
Branch: `main`
Focus: **Personal CS2 Demo Analytics, High-Level Pro Comparison & AI Coaching (100% Offline-First)**

---

## Phase A — Limpeza & Nova Base (Remover Smokes/Lineups)
- **V2-TASK-01:** Limpeza do Backend (remover `lineups`, `command_resolver`, GSI live HUD e `data/lineups/`, mantendo `maps`/`callouts` para heatmaps e `/ws/copilot` para jobs) — `COMPLETED` (`backend/app/main.py`, `backend/app/routers/ws_router.py`, `backend/app/seed.py`, `backend/tests/test_api.py`)
- **V2-TASK-02:** Limpeza do Frontend (remover `LineupViewer`, `EconomyPanel`, `MapFloorplanSvg` e criar navegação V2: Dashboard, Minhas Demos, Biblioteca Pro, Coach IA) — `COMPLETED` (`frontend/src/components/TopBar.tsx`, `frontend/src/components/TacticalRadar.tsx`, `frontend/src/App.tsx`)
- **V2-TASK-03:** Migração SQLite v5 (`demo_analytics_v2`: `demo_type` mine/pro, `demo_mistakes`, `pro_benchmarks_v2`) — `COMPLETED` (`backend/app/migrations.py`, `backend/tests/test_api.py`)

## Phase B — Motor de Extração Profunda (`demoparser2` Rust)
- **V2-TASK-04:** Extrator Profundo de Demo (kills com X/Y, `player_hurt` ADR/UtilDmg, `player_blind`, compras vs granadas, trades, clutches, vantagens numéricas) — `COMPLETED` (`backend/app/analytics/normalizer.py`, `backend/tests/test_analytics.py`)
- **V2-TASK-05:** Mapeador Coordenadas CS2 → Radar & Callout (conversão Source 2 X/Y → radar `0..100` e identificação de callout) — `COMPLETED` (`backend/app/analytics/coord_mapper.py`, `backend/app/tactical/radar.py`, `backend/tests/test_analytics.py`)
- **V2-TASK-06:** Detetor Automático de Erros por Ronda (utilitários desperdiçados, opening deaths isoladas, rondas perdidas em vantagem, team-flashes, mortes repetidas) — `COMPLETED` (`backend/app/analytics/mistake_detector.py`, `backend/app/routers/analytics.py`, `backend/tests/test_analytics.py`)
- **V2-TASK-07:** Ingestão Manual via Background Jobs (upload drag-and-drop `.dem`/`.dem.gz` para Minha Demo ou Demo Pro com progresso via WebSocket) — `COMPLETED` (`backend/app/routers/intel.py`, `backend/app/services/demo_parser.py`, `backend/tests/test_api.py`)

## Phase C — Motor de Comparação (`Tu vs. Jogadores de Alto Nível`)
- **V2-TASK-08:** Perfis de Referência Pro por Mapa & Lado (agregação automática das demos em `data/demos/pro/`) — `COMPLETED` (`backend/app/analytics/pro_benchmarks.py`, `backend/app/analytics/persistence.py`, `backend/app/services/demo_parser.py`, `backend/app/routers/analytics.py`, `backend/tests/test_api.py`)
- **V2-TASK-09:** Motor de Comparação & Gap Score (deltas e scores por pilar: Aim, Posicionamento, Utilitários, Trades/Impacto, Clutches) — `COMPLETED` (`backend/app/analytics/comparison.py`, `backend/app/routers/analytics.py`, `backend/tests/test_api.py`)

## Phase D — Coach IA (Onde Erraste & Como Melhorar)
- **V2-TASK-10:** Dossiê Estruturado para IA (deltas `Tu vs. Pro` + erros ronda a ronda em JSON compacto) — `COMPLETED` (`backend/app/coaching/dossier.py`, `backend/app/routers/coaching.py`, `backend/tests/test_api.py`)
- **V2-TASK-11:** Análise IA por Partida (O que fizeste bem, Top 5 Erros Críticos por ronda, O que os Pros fazem diferente, Plano de treino) — `COMPLETED` (`backend/app/coaching/match_coach.py`, `backend/app/routers/coaching.py`, `backend/tests/test_api.py`)
- **V2-TASK-12:** Chat Interativo sobre a Demo (perguntas específicas sobre qualquer partida analisada) — `COMPLETED` (`backend/app/coaching/match_coach.py`, `backend/app/routers/coaching.py`, `backend/tests/test_api.py`)

## Phase E — Nova Interface Focada em Análise Pessoal & Release
- **V2-TASK-13:** Dashboard Pessoal & Evolução (KPIs, gráfico de evolução e barras `Tu vs. Pros`) — `COMPLETED` (`frontend/src/components/PersonalDashboard.tsx`, `frontend/src/App.tsx`, `frontend/src/api.ts`, `frontend/src/types.ts`)
- **V2-TASK-14:** Página de Detalhe da Demo (Heatmap real kills/mortes no radar, lista de erros por ronda, Coach IA e Chat) — `COMPLETED` (`frontend/src/components/MatchDetailCoach.tsx`, `frontend/src/App.tsx`)
- **V2-TASK-15:** Gestor de Demos (Minhas & Biblioteca Pro com upload drag-and-drop e estado dos jobs) — `COMPLETED` (`frontend/src/components/DemoLibraryManager.tsx`, `frontend/src/App.tsx`)
- **V2-TASK-16:** Testes de Regressão, Documentação Final e Release V2 — `COMPLETED` (`README.md`, `TASKS.md`)

## Phase F — V2.1 (Gemini IA, Utilitários no Heatmap, Missed Shots/Spray & Scoreboard)
- **V2.1-TASK-01:** Integração Gemini (`gemini-flash-lite-latest`, baixo consumo de tokens + fallback gracioso) — `COMPLETED` (`backend/app/config.py`, `backend/app/services/ai_provider.py`, `backend/tests/test_api.py`)
- **V2.1-TASK-02:** Utilitários (Smokes, Molotovs, Flashes, HE) no Heatmap — `COMPLETED` (`backend/app/analytics/mistake_detector.py`, `frontend/src/components/MatchDetailCoach.tsx`, `backend/tests/test_api.py`)
- **V2.1-TASK-03:** Extração de Tiros, Missed Shots, Accuracy % & Spray Control (`weapon_fire` + migração v8) — `COMPLETED` (`backend/app/migrations.py`, `backend/app/analytics/normalizer.py`, `backend/app/analytics/persistence.py`, `backend/app/analytics/comparison.py`, `backend/app/coaching/dossier.py`, `backend/tests/test_api.py`)
- **V2.1-TASK-04:** Scoreboard Completo & Painel de Pontaria/Spray no Frontend — `COMPLETED` (`frontend/src/types.ts`, `frontend/src/components/MatchDetailCoach.tsx`)
- **V2.1-TASK-05:** Cache da Análise IA na BD & Verificação Final — `COMPLETED` (`backend/app/migrations.py`, `backend/app/coaching/match_coach.py`, `backend/app/routers/coaching.py`, `backend/tests/test_api.py`)

## Phase G — Simulador Tático 2D ("O que devias ter feito")
- **SIM-TASK-01:** Migração SQLite v10 (`round_player_frames` & `round_simulations_cache`) — `COMPLETED` (`backend/app/migrations.py`, `backend/tests/test_api.py`)
- **SIM-TASK-02:** Extrator de Frames X/Y por Tick (`demoparser2`) — `COMPLETED` (`backend/app/analytics/round_replay.py`, `backend/app/services/demo_parser.py`, `backend/tests/test_api.py`)
- **SIM-TASK-03:** Endpoint de Replay Real da Ronda — `COMPLETED` (`backend/app/routers/analytics.py`, `backend/tests/test_api.py`)
- **SIM-TASK-04:** Schema Estrito `SimulationScenario` — `COMPLETED` (`backend/app/coaching/simulation_schema.py`, `backend/tests/test_api.py`)
- **SIM-TASK-05:** Base Tática por Mapa (`data/tactics/{map}.json`) — `COMPLETED` (`data/tactics/tactics_library.json`, `backend/app/coaching/tactics_library.py`, `backend/tests/test_api.py`)
- **SIM-TASK-06:** Gerador de Simulação IA (`POST /api/coaching/matches/{match_id}/simulate`) — `COMPLETED` (`backend/app/coaching/simulator.py`, `backend/app/routers/coaching.py`, `backend/tests/test_api.py`)
- **SIM-TASK-07:** Componente `TacticalSimulatorCanvas.tsx` (Players em Movimento) — `COMPLETED` (`frontend/src/components/TacticalSimulatorModal.tsx`, `frontend/src/types.ts`, `frontend/src/api.ts`)
- **SIM-TASK-08:** Riscos & Efeitos Animados de Utilitários — `COMPLETED` (`frontend/src/components/TacticalSimulatorModal.tsx`)
- **SIM-TASK-09:** Forma de Entrar & Timing de Equipa — `COMPLETED` (`frontend/src/components/TacticalSimulatorModal.tsx`)
- **SIM-TASK-10:** Controlos de Reprodução & Modo Comparação — `COMPLETED` (`frontend/src/components/TacticalSimulatorModal.tsx`)
- **SIM-TASK-11:** Ligações Clicáveis nas Melhorias do Coach IA — `COMPLETED` (`frontend/src/components/MatchDetailCoach.tsx`)
- **SIM-TASK-12:** Testes, Build & Documentação Final — `COMPLETED` (`backend/tests/test_api.py`, `TASKS.md`)

## Phase H — Smokes Reais & Escala Real CS2
- **REAL-TASK-01:** Escala Real de Utilitários CS2 por Mapa (`backend/app/tactical/radar.py`, `simulation_schema.py`) — `COMPLETED` (`backend/app/tactical/radar.py`, `backend/app/coaching/simulation_schema.py`, `backend/app/coaching/simulator.py`, `backend/tests/test_api.py`)
- **REAL-TASK-02:** Extrator de Utilitários Reais de Demos Pro (`pro_utilities.py` + migração v11) — `COMPLETED` (`backend/app/migrations.py`, `backend/app/analytics/pro_utilities.py`, `backend/app/services/demo_parser.py`, `backend/tests/test_api.py`)
- **REAL-TASK-03:** Enriquecimento dos Lineups Reais com Tipo de Lançamento & Choke Points — `COMPLETED` (`data/tactics/tactics_library.json`)
- **REAL-TASK-04:** Seleção Inteligente de Smokes Reais no Simulador (`simulator.py`) — `COMPLETED` (`backend/app/coaching/simulator.py`)
- **REAL-TASK-05:** Renderização Realista & Tooltip de Treino no Simulador 2D — `COMPLETED` (`frontend/src/types.ts`, `frontend/src/components/TacticalSimulatorModal.tsx`)
- **REAL-TASK-06:** Backfill das Demos Pro, Testes & Verificação Final — `COMPLETED` (`backend/app/analytics/pro_utilities.py`, `TASKS.md`)

## Phase I — Fim, Resultado Final & Sincronização de Smokes no Simulador 2D
- **SIMFIX-TASK-01:** Sincronizar Duração, Keyframes Finais & `outcome_pt` — `COMPLETED` (`backend/app/coaching/simulation_schema.py`, `backend/app/coaching/simulator.py`)
- **SIMFIX-TASK-02:** Sincronizar Timing das Smokes/Flashes com a Posição dos Pontos — `COMPLETED` (`backend/app/coaching/simulator.py`)
- **SIMFIX-TASK-03:** Pausa Automática no Final & Banner de Resultado no Frontend — `COMPLETED` (`frontend/src/types.ts`, `frontend/src/components/TacticalSimulatorModal.tsx`)
- **SIMFIX-TASK-04:** Replay Real Completo da Ronda — `COMPLETED` (`backend/app/coaching/simulator.py`)
- **SIMFIX-TASK-05:** Testes & Verificação Final — `COMPLETED` (`backend/tests/test_api.py`, `TASKS.md`)

## Phase J — Espaço, Tiros/Sucesso, Eficiência API, Economia & Auto-Coach
- **STOR-TASK-01:** Parse Temporário sem Duplicar `.dem` — `COMPLETED` (`backend/app/services/demo_parser.py`, `backend/tests/test_api.py`)
- **STOR-TASK-02:** Compressor `.dem.zst` & Config `demo_storage_mode` — `COMPLETED` (`backend/app/config.py`, `backend/app/services/demo_storage.py`, `backend/tests/test_api.py`)
- **STOR-TASK-03:** Aplicar Política de Retenção Pós-Parse — `COMPLETED` (`backend/app/services/demo_parser.py`)
- **STOR-TASK-04:** Endpoints de Auditoria & Limpeza em Lote — `COMPLETED` (`backend/app/routers/intel.py`, `backend/tests/test_api.py`)
- **STOR-TASK-05:** Painel de Espaço em Disco na UI — `COMPLETED` (`frontend/src/api.ts`, `frontend/src/components/DemoLibraryManager.tsx`)
- **STOR-TASK-06:** Schema `SimShotExchange` & `WinPrediction` — `COMPLETED` (`backend/app/coaching/simulation_schema.py`, `frontend/src/types.ts`)
- **STOR-TASK-07:** Cálculo de Previsão de Sucesso (%) — `COMPLETED` (`backend/app/coaching/duel_predictor.py`, `backend/app/coaching/simulator.py`)
- **STOR-TASK-08:** Gerador de Trocas de Tiros (`shot_exchanges`) — `COMPLETED` (`backend/app/coaching/duel_predictor.py`, `backend/app/coaching/simulator.py`)
- **STOR-TASK-09:** Visualização de Tiros & Previsão na UI — `COMPLETED` (`frontend/src/components/TacticalSimulatorModal.tsx`)
- **STOR-TASK-10:** Connection Pooling & Retry/Backoff no `ai_provider.py` — `COMPLETED` (`backend/app/services/ai_provider.py`)
- **STOR-TASK-11:** Cache TTL em `/api/intel/ai/models` — `COMPLETED` (`backend/app/services/ai_provider.py`)
- **STOR-TASK-12:** Auditoria de Chamadas Duplicadas no Frontend — `COMPLETED` (`frontend/src/components/MatchDetailCoach.tsx`)
- **ECON-TASK-01:** Extração de Compras & Tier Económico por Ronda (Migração v12) — `COMPLETED` (`backend/app/migrations.py`, `backend/app/analytics/round_economy.py`, `backend/app/services/demo_parser.py`)
- **ECON-TASK-02:** Padrões Económicos & Sucesso dos Pros por Budget — `COMPLETED` (`backend/app/analytics/round_economy.py`, `backend/app/services/demo_parser.py`)
- **ECON-TASK-03:** Injetar Armas & Budget no Dossiê do Coach IA — `COMPLETED` (`backend/app/coaching/dossier.py`, `backend/app/coaching/match_coach.py`)
- **ECON-TASK-04:** Perfis Balísticos por Arma (`weapon_profiles.py`) — `COMPLETED` (`backend/app/coaching/weapon_profiles.py`, `backend/app/coaching/simulation_schema.py`, `backend/app/coaching/simulator.py`)
- **ECON-TASK-05:** Seletor de Budget/Arma & Boost Pro no Simulador 2D — `COMPLETED` (`frontend/src/api.ts`, `frontend/src/components/TacticalSimulatorModal.tsx`)
- **ECON-TASK-06:** Testes Dedicados de Economia & Armas por Ronda — `COMPLETED` (`backend/tests/test_api.py`, `backend/app/analytics/round_economy.py`)
- **AUTO-TASK-01:** Schema de Feedback por Categorias (`match_coach.py`) — `COMPLETED` (`backend/app/coaching/match_coach.py`, `frontend/src/types.ts`)
- **AUTO-TASK-02:** Auto-Análise Automática no Upload de Demo Pessoal (`intel.py`) — `COMPLETED` (`backend/app/routers/intel.py`, `backend/app/services/demo_parser.py`)
- **AUTO-TASK-03:** Notificação Imediata Pós-Upload na UI — `COMPLETED` (`frontend/src/App.tsx`)
- **AUTO-TASK-04:** Painel de Categorias no `MatchDetailCoach.tsx` — `COMPLETED` (`frontend/src/components/MatchDetailCoach.tsx`)
- **STOR-TASK-13:** Testes Unitários & Build Completo — `COMPLETED` (`43 passed`, `tsc -b frontend` & `vite build` OK)
- **STOR-TASK-14:** Lista de Melhorias Futuras (Coaching IA & App) — `COMPLETED` (entregue no relatório final)

## Phase K — Coaching Avançado CS2 & Automação Total
- **AIM-TASK-01:** Migração SQLite v13 (`player_aim_mechanics` + métricas Pro) — `COMPLETED` (`backend/app/migrations.py`)
- **AIM-TASK-02:** Extrator de Crosshair Placement Error (°), TTD (ms) & Counter-Strafe (`backend/app/analytics/aim_mechanics.py`) — `COMPLETED` (`backend/app/analytics/aim_mechanics.py`, `backend/app/services/demo_parser.py`)
- **AIM-TASK-03:** Integração no Dossiê IA & Cartões UI — `COMPLETED` (`backend/app/analytics/comparison.py`, `backend/app/coaching/dossier.py`, `frontend/src/types.ts`, `frontend/src/components/MatchDetailCoach.tsx`)
- **STRAFE-TASK-01:** Deteção de `MOVING_SHOT` & Alertas na Categoria Mira — `COMPLETED` (`backend/app/coaching/match_coach.py`)
- **STRAFE-TASK-02:** Testes Unitários de Mecânicas de Mira — `COMPLETED` (`backend/tests/test_analytics.py`)
- **SPACE-TASK-01..03:** Analisador de Spacing de Equipa & Peeks Isolados + Testes — `COMPLETED` (`backend/app/analytics/team_spacing.py`, `backend/app/services/demo_parser.py`, `backend/app/coaching/match_coach.py`, `backend/tests/test_analytics.py`)
- **DRILL-TASK-01..03:** Treinos Exportáveis (`.cfg` & Comandos Consola CS2) + Testes — `COMPLETED` (`backend/app/coaching/practice_cfg.py`, `backend/app/routers/coaching.py`, `frontend/src/api.ts`, `frontend/src/components/MatchDetailCoach.tsx`, `backend/tests/test_api.py`)
- **TREND-TASK-01..03:** Tendência Multi-Partida por Categoria & Sparklines — `COMPLETED` (`backend/app/analytics/trends.py`, `backend/app/routers/analytics.py`, `frontend/src/api.ts`, `frontend/src/components/PersonalDashboard.tsx`, `backend/tests/test_api.py`)
- **WATCH-TASK-01..03:** Auto-Watcher (`.dem`/`.gz`/`.zst`, deduplicação BD) ligado ao Auto-Coach WS — `COMPLETED` (`backend/app/services/demo_watcher.py`, `backend/app/routers/intel.py`, `frontend/src/api.ts`, `frontend/src/components/DemoLibraryManager.tsx`, `backend/tests/test_api.py`)
- **FINAL-TASK-01:** Regressão Completa (`pytest -v`), TypeScript (`tsc -b`) & Vite Build — `COMPLETED`

## Phase L — Utilitários Inteligentes & Sincronizados na Simulação 2D
- **UTIL-SIM-01..04:** Auditoria de utilitários reais da ronda, seletor tático por contexto/ECO, validação anti-team-flash/linha de visão e sincronização pré-contacto (`backend/app/coaching/utility_planner.py`) — `COMPLETED`
- **UTIL-SIM-05:** Integração no `simulator.py`, schema `utility_verdict_pt` e `SIM_TEXT_PROMPT` — `COMPLETED`
- **UTIL-SIM-06:** Indicador de qualidade de utilitários na UI (`frontend/src/components/TacticalSimulatorModal.tsx`, `frontend/src/types.ts`) — `COMPLETED`
- **UTIL-SIM-07..08:** Testes unitários (`test_utility_planner_eco_team_flash_and_timing`) & Build completo — `COMPLETED`

## Phase M — Feedback Loop & Prompt Tuning Dinâmico (Essencial)
- **FB-TASK-01:** Migração SQLite v14 (`ai_coaching_feedback`) — `COMPLETED` (`backend/app/migrations.py`)
- **FB-TASK-02:** Motor `feedback_tuning.py` (regras essenciais apenas com nota explícita + export `.jsonl` + invalidação de cache) — `COMPLETED` (`backend/app/coaching/feedback_tuning.py`)
- **FB-TASK-03:** Endpoints REST (`POST/GET/DELETE /api/coaching/feedback` + `export`) — `COMPLETED` (`backend/app/routers/coaching.py`)
- **FB-TASK-04:** Injeção dinâmica no `match_coach.py` e `simulator.py` — `COMPLETED` (`backend/app/coaching/match_coach.py`, `backend/app/coaching/simulator.py`)
- **FB-TASK-05:** UI de avaliação (`👍`/`👎`) & regras aprendidas em `MatchDetailCoach.tsx` e `TacticalSimulatorModal.tsx` — `COMPLETED`
- **FB-TASK-06..07:** Testes unitários, Build completo & Reinício — `COMPLETED`

## Phase N — Comparação de Posições Pro por Mapa, Lado & Momento
- **PROPOS-01..03:** Migração v15 (`pro_position_anchors`), agregador em `pro_positions.py` (estrito por `map_slug`, `side` CT/TR e `time_bucket`), integração no `demo_parser.py`, `dossier.py` e `simulator.py` + testes (`52 passed`) — `COMPLETED`

## Phase O — Foco Interativo em Kills & Mortes no Heatmap
- **DUEL-01..06:** Endpoint `/duel-focus` (`duel_focus.py`, trajetórias 5–10s de YOU + até 2 inimigos/colega na zona, avaliação da jogada e dica de trade), clique nos pontos do Heatmap (`MatchDetailCoach.tsx`, seletor `5s/8s/10s`, setas de caminho) e testes (`53 passed`) — `COMPLETED`
