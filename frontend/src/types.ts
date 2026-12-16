export type SideType = 'CT' | 'TR';
export type SideRelevanceType = 'CT' | 'TR' | 'BOTH';
export type UtilityType = 'SMOKE' | 'MOLOTOV' | 'FLASH' | 'HE';
export type ThrowType =
  | 'JUMPTHROW'
  | 'W_JUMPTHROW'
  | 'LEFT_CLICK'
  | 'RIGHT_CLICK'
  | 'LEFT_RIGHT_CLICK'
  | 'RUNNING'
  | 'WALK_JUMPTHROW';
export type DifficultyType = 'EASY' | 'MEDIUM' | 'HARD';
export type BuyTierType = 'ECO' | 'FORCE_BUY' | 'HALF_BUY' | 'FULL_BUY';

export interface MapSummary {
  id: number;
  slug: string;
  name: string;
  active_duty: boolean;
  radar_image_url: string;
  tactical_focus?: string;
  meta_note?: string;
  callouts_count: number;
  lineups_count: number;
}

export interface Callout {
  id: number;
  map_id: number;
  map_slug: string;
  name_en: string;
  aliases_en: string[];
  name_pt: string;
  description_pt: string;
  radar_x: number;
  radar_y: number;
  side_relevance: SideRelevanceType;
  tip_pt: string;
}

export interface Lineup {
  id: number;
  map_id: number;
  map_slug: string;
  title: string;
  side: SideType;
  utility_type: UtilityType;
  from_callout: string;
  to_callout: string;
  throw_type: ThrowType;
  difficulty: DifficultyType;
  instructions_pt: string;
  position_image_url: string;
  aim_image_url: string;
  result_image_url: string;
  video_url: string;
  tags: string[];
  created_at: string;
}

export interface EconomyRequest {
  map_slug: string;
  side: SideType;
  money: number;
  buy_tier_override?: BuyTierType | null;
  round_number?: number;
  score_us?: number;
  score_them?: number;
  loss_bonus_level?: number;
  has_armor?: boolean;
  has_helmet?: boolean;
  has_defuse_kit?: boolean;
}

export interface EconomyRecommendation {
  map_slug: string;
  side: SideType;
  money: number;
  round_number: number;
  score_us: number;
  score_them: number;
  loss_bonus_amount: number;
  next_round_min_money: number;
  buy_tier: BuyTierType;
  primary_weapon: string;
  secondary_weapon: string;
  armor: string;
  utility_loadout: string[];
  estimated_cost: number;
  remaining_money: number;
  recommended_position: string;
  priority_utility: string;
  reasoning_pt: string;
  source: 'rules+stats' | 'llm';
}

export interface CommandResponse {
  intent: 'SHOW_LINEUP' | 'HIGHLIGHT_CALLOUT' | 'SWITCH_MAP' | 'ECONOMY_ADVICE' | 'UNKNOWN';
  resolved_map_slug: string | null;
  callout: Callout | null;
  lineups: Lineup[];
  message_pt: string;
  broadcasted: boolean;
}

export interface GsiState {
  active: boolean;
  map_slug: string | null;
  phase: string | null;
  round_phase: string | null;
  side: SideType | null;
  money: number | null;
  health: number | null;
  armor: number | null;
  helmet: boolean;
  defusekit: boolean;
  score_ct: number;
  score_t: number;
  recommendation: EconomyRecommendation | null;
}

export interface WsEvent {
  type:
    | 'CONNECTED'
    | 'MAP_SWITCHED'
    | 'CALLOUT_HIGHLIGHTED'
    | 'LINEUP_FOCUSED'
    | 'GSI_UPDATE'
    | 'ECONOMY_UPDATED'
    | 'COMMAND_RESULT'
    | 'JOB_UPDATED'
    | 'PONG';
  payload?: Record<string, unknown>;
}

export interface ProMetaBenchmark {
  id: number;
  map_slug: string;
  side: SideType;
  buy_tier: BuyTierType;
  top_weapons: string[];
  priority_smokes: string[];
  key_positions: string[];
  avg_utility_dmg: number;
  avg_flash_assists: number;
  win_rate_pct: number;
  sample_matches: number;
  source: string;
  notes_pt: string;
  updated_at: string;
}

export interface AiStatus {
  ai_provider: string;
  ai_model: string;
  ai_vision_model: string;
  ai_configured: boolean;
  offline_mode: boolean;
}

export interface LocalDemoFile {
  filename: string;
  demo_type?: 'mine' | 'pro';
  size_mb: number;
  path: string;
  is_parsed?: boolean;
}

export interface ParsePendingResponse {
  queued_count: number;
  skipped_count: number;
  queued_files: string[];
  job_ids: string[];
  message_pt: string;
}

export interface CoachingReport {
  map_focus: string;
  source: string;
  recent_matches: Array<{
    id: number;
    match_id_external: string;
    map_slug: string;
    demo_path: string;
    result: string;
    score_us: number;
    score_them: number;
    parsed_at: string;
  }>;
  top_weapons: Array<{
    weapon_name: string;
    buys_count: number;
    kills: number;
    deaths: number;
    kd: number;
    adr: number;
    hs_pct: number;
  }>;
  strengths_pt: string[];
  weaknesses_pt: string[];
  action_plan_pt: string[];
}

export interface ProBenchmarkV2 {
  id: number;
  map_slug: string;
  side: 'CT' | 'TR';
  avg_adr: number;
  avg_kd: number;
  avg_hs_pct: number;
  avg_opening_success_pct: number;
  avg_trade_pct: number;
  avg_util_per_round: number;
  avg_flash_assists: number;
  sample_demos: number;
  updated_at: string;
}

export interface PillarScore {
  pillar: string;
  score: number;
  pro_target: number;
}

export interface ScoreboardPlayerRow {
  player_name: string;
  team: string;
  kills: number;
  deaths: number;
  assists: number;
  headshots: number;
  adr: number;
  hs_pct: number;
  kd_ratio: number;
  opening_kills: number;
  opening_deaths: number;
  flash_assists: number;
  utility_thrown: number;
  shots_fired: number;
  shots_hit: number;
  missed_shots: number;
  accuracy_pct: number;
  spray_shots: number;
  spray_accuracy_pct: number;
}

export interface MatchCompareResponse {
  match_id: number;
  map_slug: string;
  result: string;
  score: string;
  total_rounds: number;
  player_name: string;
  overall_gap_score: number;
  player_metrics: {
    adr: number;
    kd: number;
    hs_pct: number;
    opening_success_pct: number;
    trade_pct: number;
    util_per_round: number;
    flash_assists: number;
    kills: number;
    deaths: number;
    assists: number;
    headshots?: number;
    opening_kills?: number;
    opening_deaths?: number;
    utility_thrown?: number;
    shots_fired?: number;
    shots_hit?: number;
    missed_shots?: number;
    accuracy_pct?: number;
    spray_shots?: number;
    spray_accuracy_pct?: number;
    avg_ttd_ms?: number;
    avg_crosshair_error_deg?: number;
    counter_strafe_pct?: number;
    moving_shots_pct?: number;
    avg_teammate_spacing_units?: number;
    isolated_peeks_count?: number;
    tradable_deaths_count?: number;
  };
  pro_metrics: {
    avg_adr: number;
    avg_kd: number;
    avg_hs_pct: number;
    avg_opening_success_pct: number;
    avg_trade_pct: number;
    avg_util_per_round: number;
    avg_flash_assists: number;
    avg_ttd_ms?: number;
    avg_crosshair_error_deg?: number;
    avg_counter_strafe_pct?: number;
    sample_demos: number;
  };
  deltas: Record<string, number>;
  pillars: PillarScore[];
  mistake_counts: Record<string, number>;
  benchmarks_by_side: ProBenchmarkV2[];
  scoreboard?: ScoreboardPlayerRow[];
}

export interface DemoMistake {
  id: number;
  match_id: number;
  round_num: number;
  tick: number;
  player_name: string;
  side: string;
  callout: string;
  mistake_type: string;
  severity: 'LOW' | 'MEDIUM' | 'HIGH';
  description_pt: string;
}

export interface DemoEventXY {
  id: number;
  match_id: number;
  round_num: number;
  tick: number;
  event_type: 'KILL' | 'DEATH' | 'SMOKE' | 'MOLOTOV' | 'FLASH' | 'HE';
  player_name: string;
  side: string;
  weapon: string;
  callout: string;
  radar_x: number;
  radar_y: number;
  is_headshot: number;
  round_t_sec?: number | null;
  budget_tier?: string | null;
}

export interface SessionGameStat {
  game_index: number;
  match_id: number;
  map_slug: string;
  result: string;
  adr: number;
  kd: number;
  hs_pct: number;
  counter_strafe_pct: number;
  avg_ttd_ms: number;
}

export interface SessionDaySummary {
  session_day: string;
  games_count: number;
  wins: number;
  avg_adr: number;
  avg_counter_strafe_pct: number;
  avg_ttd_ms: number;
  games: SessionGameStat[];
}

export interface SessionsFatigueResponse {
  player_name: string;
  sessions_count: number;
  fatigue_detected: boolean;
  alert_pt: string;
  comparison: {
    early_games_count: number;
    late_games_count: number;
    early_counter_strafe_pct: number;
    late_counter_strafe_pct: number;
    early_ttd_ms: number;
    late_ttd_ms: number;
  };
  sessions: SessionDaySummary[];
}

export interface DuelPoint {
  player_name: string;
  side: string;
  x: number;
  y: number;
  callout: string;
  weapon?: string;
  yaw?: number | null;
  world_z?: number | null;
}

export interface DuelFocusResponse {
  event: DemoEventXY;
  round_num: number;
  you_point: DuelPoint;
  opponent_point: DuelPoint | null;
  angle_diff_deg?: number | null;
  duel_angle_classification?: 'BACKSTAB' | 'OFF_ANGLE' | 'FRONTAL' | 'UNKNOWN';
  duel_angle_label_pt?: string;
  verdict_pt: string;
}

export interface MatchCategoryFeedback {
  name: string;
  status: 'BOM' | 'MELHORAR' | 'CRÍTICO';
  summary_pt: string;
  tip_pt: string;
}

export interface MatchAnalysisResponse {
  match_id: number;
  player_name: string;
  map_slug: string;
  overall_gap_score: number;
  source: string;
  summary_pt: string;
  what_you_did_well: string[];
  top_critical_mistakes: Array<{
    round: number;
    callout: string;
    issue_pt: string;
    fix_pt: string;
  }>;
  pro_comparison_insights: string[];
  categories?: MatchCategoryFeedback[];
  training_plan: Array<{
    focus: string;
    drill: string;
    duration_min: number;
  }>;
}

export interface MatchChatResponse {
  match_id: number;
  question: string;
  source: string;
  answer_pt: string;
  referenced_rounds: number[];
  suggested_followups: string[];
}

export interface BackgroundJobInfo {
  id: string;
  job_type: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  progress_pct: number;
  message_pt?: string;
  error?: string | null;
  created_at?: string;
}

export interface SimKeyframe {
  t: number;
  x: number;
  y: number;
  yaw: number;
  z?: number | null;
  alive?: boolean;
}

export interface SimPlayerActor {
  id: string;
  label: string;
  role: 'YOU' | 'TEAMMATE' | 'ENEMY';
  keyframes: SimKeyframe[];
}

export interface SimRoute {
  label_pt: string;
  role: 'ENTRY' | 'SUPPORT' | 'LURK' | 'RETAKE';
  points: Array<{ x: number; y: number }>;
}

export interface SimTrajectoryPoint {
  t: number;
  x: number;
  y: number;
  z?: number | null;
}

export interface SimUtilityAction {
  type: 'SMOKE' | 'FLASH' | 'MOLOTOV' | 'HE';
  utility_id?: number | null;
  thrower_label: string;
  from_x: number;
  from_y: number;
  to_x: number;
  to_y: number;
  throw_sec: number;
  detonate_sec: number;
  duration_sec: number;
  throw_type?: string;
  callout_from?: string;
  callout_to?: string;
  note_pt: string;
  trajectory?: SimTrajectoryPoint[];
}

export interface SimShotExchange {
  t: number;
  shooter_role: 'YOU' | 'TEAMMATE' | 'ENEMY';
  from_x: number;
  from_y: number;
  to_x: number;
  to_y: number;
  hit: boolean;
  headshot: boolean;
  weapon: string;
}

export interface WinPrediction {
  real_win_pct: number;
  simulated_win_pct: number;
  delta_pct: number;
  weapon_used: string;
  budget_tier: string;
  player_accuracy_pct: number;
  player_hs_pct: number;
  player_spray_pct: number;
  factors_pt: string[];
}

export interface SimulationScenario {
  match_id: number;
  round_num: number;
  map_slug: string;
  side: 'CT' | 'TR';
  title_pt: string;
  summary_pt: string;
  outcome_pt?: string;
  utility_verdict_pt?: string;
  target_zone: string;
  duration_sec: number;
  smoke_radius_pct?: number;
  molotov_radius_pct?: number;
  source: string;
  cached: boolean;
  players: SimPlayerActor[];
  routes: SimRoute[];
  utilities: SimUtilityAction[];
  captions: Array<{ t: number; text_pt: string }>;
  shot_exchanges?: SimShotExchange[];
  win_prediction?: WinPrediction | null;
}

export interface RoundReplayResponse {
  match_id: number;
  map_slug: string;
  round_num: number;
  duration_sec: number;
  frames: Array<{
    t_sec: number;
    players: Array<{
      player_name: string;
      side: 'CT' | 'TR';
      x: number;
      y: number;
      yaw: number;
      z?: number | null;
      is_alive: boolean;
    }>;
  }>;
  events: DemoEventXY[];
}
