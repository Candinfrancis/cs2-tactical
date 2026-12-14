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
  faceit_api_configured: boolean;
}

export interface FaceitSyncResponse {
  status: string;
  message_pt: string;
  players_analyzed: number;
  matches_analyzed: number;
  maps_updated: string[];
}

export interface LocalDemoFile {
  filename: string;
  size_mb: number;
  path: string;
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
