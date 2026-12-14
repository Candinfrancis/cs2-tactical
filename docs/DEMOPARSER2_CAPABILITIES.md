# demoparser2 Capabilities & Phase 1 Extraction Blueprint (TASK-06)

- **Installed Package:** `demoparser2==0.42.2` (Rust-backed native Python 3.14 wheel inside `backend/.venv`)

## 1. Verified `DemoParser` Methods
| Method | Phase 1–2 Usage |
| :--- | :--- |
| `parse_header()` | Map name (`de_mirage`, etc.), server name, playback ticks/duration. |
| `parse_player_info()` | SteamID64, player names, team membership for roster & match persistence (`TASK-08`, `TASK-09`). |
| `parse_event(name, player=..., other=...)` | Single event DataFrame extraction with synchronized player properties (`X`, `Y`, `Z`, `team_name`, `health`, `armor`, `balance`, `total_rounds_played`). |
| `parse_events(names, player=..., other=...)` | Batch multi-event extraction in a single Rust pass (huge performance win for `TASK-07` & `TASK-41`). |
| `parse_grenades()` | Full grenade trajectories (`X`, `Y`, `Z`, tick, thrower, grenade type) for utility & lineup clustering (`TASK-16`, `TASK-22`). |
| `parse_ticks(props, ticks=...)` | Snapshot player economy (`balance`, `current_equip_value`), alive counts (clutch detection `TASK-15`), and buy-time state. |
| `list_game_events()` | Introspection of all CS2 Source 2 events recorded in a given `.dem`. |

## 2. Core CS2 Events Mapped to Analytics Tasks
- **Match & Rounds (`TASK-07`, `TASK-08`, `TASK-12`):** `round_start`, `round_freeze_end`, `round_end`, `round_officially_ended`, `bomb_planted`, `bomb_defused`, `bomb_exploded`.
- **Kills, Openings, Trades, Weapons (`TASK-09`, `TASK-10`, `TASK-13`, `TASK-14`):** `player_death` (with `attacker_name`, `attacker_steamid`, `user_name`, `user_steamid`, `weapon`, `headshot`, `penetrated`, `thrusmoke`, `attackerblind`, `assister_name`, `assistedflash`, plus player `X`/`Y`/`team_name`/`total_rounds_played`).
- **Damage & ADR (`TASK-09`, `TASK-10`, `TASK-16`):** `player_hurt` (`dmg_health`, `weapon`, `attacker_steamid`, `user_steamid`).
- **Utility (`TASK-16`):** `smokegrenade_detonate`, `flashbang_detonate`, `hegrenade_detonate`, `inferno_startburn`, `player_blind` (`blind_duration`, `attacker_steamid`, `user_steamid`), `item_purchase` (bought vs thrown).
- **Clutches (`TASK-15`):** Derived from `player_death` timestamps + alive player tracking per round (`1v1` through `1v5` attempts & wins).

## 3. Normalized Event Contract (`TASK-07`)
All raw DataFrames from `demoparser2` will be normalized into deterministic Python dataclasses/dicts (`NormalizedDemo`) decoupled from `demoparser2` internals so analytics computations (`TASK-08`–`TASK-17`) can be unit-tested with synthetic fixtures without requiring 150 MB `.dem` binaries in Git.
