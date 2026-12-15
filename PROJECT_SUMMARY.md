# CS2 Demo Coach AI — Resumo Completo do Projeto

**Repositório:** `C:\pessoal\cs2-tactical` (`main`)  
**Stack:** Python 3.14 + FastAPI + SQLite WAL (`127.0.0.1:18420`) | `demoparser2` (Rust) | Gemini IA | React + TypeScript + Vite + Tailwind (`127.0.0.1:15173`)  
**Estado:** 53 testes backend (`pytest`) a passar, `tsc -b` e `vite build` sem erros.

---

## 1. O que a App Faz Hoje

1. **Gestor de Demos & Redução de Espaço (`DemoLibraryManager`):**
   - Upload drag-and-drop (múltiplos ficheiros) de `.dem`, `.dem.gz` e `.dem.zst` (FACEIT) para **Minhas Demos** ou **Biblioteca Pro**.
   - Descompressão temporária automática (não duplica `.dem` em disco) + compressor `.dem.zst` e política `db_only` no painel de Espaço em Disco.
   - **Auto-Watcher** ativo para `.dem`, `.dem.gz` e `.dem.zst` (com deduplicação na BD) que analisa demos novas automaticamente e dispara o **Auto-Coach Pós-Upload** via WebSocket.

2. **Motor de Análise & Comparação vs. Pros:**
   - Extrai kills, mortes, utilitários (`SMOKE`, `FLASH`, `MOLOTOV`, `HE`), compras/economia por ronda (`ECO`, `FORCE_BUY`, `HALF_BUY`, `FULL_BUY`), precisão, *missed shots*, *spray accuracy*, **Time-to-Damage (TTD ms)**, **Crosshair Placement Error (°)**, **Counter-Strafe (%)** e **Spacing de Equipa (peeks isolados)**.
   - Agrega referências Pro estritamente por **mapa (`map_slug`) + lado (`CT` / `TR`)** para métricas, economia, utilitários reais (`pro_real_utilities`) e posições (`pro_position_anchors`).

3. **Dashboard Pessoal & Tendências (`PersonalDashboard`):**
   - KPIs, evolução ADR por partida, barras *Tu vs. Pros* e **Tendência Multi-Partida por Categoria** com sparklines SVG.

4. **Heatmap Real, Coach IA & Treinos (`MatchDetailCoach`):**
   - **Heatmap Real** com radares oficiais CS2, **Callouts** no mapa (com toggle), filtros `Kills | Mortes | Utilitários | Callouts | Só Jogador`.
   - **Clique em Kill/Morte:** esconde os restantes pontos e mostra exatamente onde estavas (**Tu** a verde) e onde estava **quem mataste / quem te matou** (vermelho) ligados por linha tracejada + resumo da ronda.
   - **Coach IA (Gemini + fallback determinístico):** análise por 5 categorias (*Mira & Spray*, *Economia & Compras*, *Posicionamento & Openings*, *Utilitários*, *Trades & Clutches*), chat interativo sobre a demo, e exportação de treinos personalizados para **`.cfg` / Comandos de Consola CS2**.
   - **Feedback Loop & Prompt Tuning Essencial:** botões **👍 Útil / 👎 Corrigir** + regras explícitas guardadas na BD (injetadas apenas quando têm nota concreta) e exportação `.jsonl`.

5. **Simulador Tático 2D (`TacticalSimulatorModal`):**
   - Baseado em frames reais da tua demo (sem inventar coordenadas fora do mapa), focado no clip curto antes do erro, com seletor de economia/arma (*Real / ECO / Force / Half / Full Buy / Pro Ideal*).
   - Validação geométrica contra os PNGs dos radares (`radar_collision.py`) para bloquear flashes/molotovs através de sólidos, arco de skybox para smokes longas e comparação com posições Pro do mesmo mapa e lado (`CT`/`TR`).

---

## 2. Principais Problemas Encontrados & Como Foram Resolvidos

| Problema encontrado | Causa raiz | Solução aplicada |
| :--- | :--- | :--- |
| **FACEIT API bloqueada (identidade/dev)** | Requisito de verificação para chave terceiro | Removida dependência da API paga/restrita; foco em upload `.dem/.zst` + `Auto-Watcher` local + demos Pro de referência. |
| **Demos Pro apareciam nas Minhas Demos / pontos de outros jogadores** | Mistura de `demo_type` e filtro de jogador | Separação estrita `mine` vs `pro`, filtro de jogador selecionado e separador próprio. |
| **Demos `.dem` muito pesadas em disco** | Ficheiros descomprimidos duplicados (~300–500 MB cada) | Descompressão em pasta temporária apagada após parse + compressão `.dem.zst` / modo `db_only`. |
| **Simulação 2D com bonecos fora do mapa / congelados / através de paredes** | Coordenadas geradas por IA, amostragem esparsa (`// 8`), corte fixo aos 72% e saltos para colegas noutra zona | Movimento ancorado exclusivamente em `round_player_frames` densos (`0.5s–1s`), sem saltos através de paredes, e fim imediato ao concluir a ação. |
| **Flashes/Smokes lançadas em `t = 0s` ou através de paredes** | Loop fixo de 3 nades em spawn sem colisão nem contexto/ECO | `utility_planner.py` + `radar_collision.py` (máscara dos PNGs do radar), respeito ao budget `ECO` e regras `👎` aplicadas deterministicamente. |
| **Warmup causava desfasamento `+1` nas rondas dos frames** | `round_end` do warmup contava como ronda 1 em `round_replay.py` | Uso de `total_rounds_played + 1` do `demoparser2` e alinhamento automático em `duel_focus.py`. |
| **Heatmap sem nomes dos sítios & clique complexo** | `MatchDetailCoach` não carregava `callouts` e o duelo animava players extra | Adicionado toggle `Callouts` no Heatmap e simplificado o clique para mostrar apenas **Tu** e **quem mataste/morri**. |
