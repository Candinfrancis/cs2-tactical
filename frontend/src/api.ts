import type {
  AiStatus,
  Callout,
  CoachingReport,
  CommandResponse,
  EconomyRecommendation,
  EconomyRequest,
  FaceitSyncResponse,
  GsiState,
  Lineup,
  LocalDemoFile,
  MapSummary,
  ProMetaBenchmark,
  SideType,
  UtilityType,
} from './types';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getMaps: () => request<MapSummary[]>('/api/maps'),

  getCallouts: (mapSlug: string, q?: string) => {
    const params = new URLSearchParams();
    if (q?.trim()) params.set('q', q.trim());
    const qs = params.toString();
    return request<Callout[]>(`/api/maps/${encodeURIComponent(mapSlug)}/callouts${qs ? `?${qs}` : ''}`);
  },

  getLineups: (filters: {
    map_slug?: string;
    side?: SideType | 'ALL';
    utility_type?: UtilityType | 'ALL';
    q?: string;
  }) => {
    const params = new URLSearchParams();
    if (filters.map_slug) params.set('map_slug', filters.map_slug);
    if (filters.side && filters.side !== 'ALL') params.set('side', filters.side);
    if (filters.utility_type && filters.utility_type !== 'ALL') {
      params.set('utility_type', filters.utility_type);
    }
    if (filters.q?.trim()) params.set('q', filters.q.trim());
    const qs = params.toString();
    return request<Lineup[]>(`/api/lineups${qs ? `?${qs}` : ''}`);
  },

  recommendEconomy: (payload: EconomyRequest, useAi = false) =>
    request<EconomyRecommendation>(`/api/economy/recommend?use_ai=${useAi ? 'true' : 'false'}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getProMeta: (mapSlug: string, side?: SideType) => {
    const qs = side ? `?side=${side}` : '';
    return request<ProMetaBenchmark[]>(`/api/intel/pro-meta/${encodeURIComponent(mapSlug)}${qs}`);
  },

  syncFaceitTop: () =>
    request<FaceitSyncResponse>('/api/intel/faceit/sync', { method: 'POST' }),

  getAiStatus: () => request<AiStatus>('/api/intel/ai/status'),

  syncMyFaceitMatches: (nickname: string) => {
    const qs = nickname.trim() ? `?nickname=${encodeURIComponent(nickname.trim())}` : '';
    return request<{ status: string; message_pt: string; matches_synced: number }>(
      `/api/intel/faceit/sync-my-matches${qs}`,
      { method: 'POST' }
    );
  },

  getCoachingReport: (mapSlug?: string, useAi = false) => {
    const params = new URLSearchParams();
    if (mapSlug) params.set('map_slug', mapSlug);
    params.set('use_ai', useAi ? 'true' : 'false');
    return request<CoachingReport>(`/api/intel/coaching/report?${params.toString()}`);
  },

  listLocalDemos: () => request<LocalDemoFile[]>('/api/intel/demos'),

  parseLocalDemo: (filename: string, playerName?: string, mode: 'player_profile' | 'pro_benchmark' = 'player_profile') => {
    const params = new URLSearchParams({ filename, mode });
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    return request<{ status: string; message_pt: string }>(
      `/api/intel/demos/parse?${params.toString()}`,
      { method: 'POST' }
    );
  },

  uploadDemo: async (
    file: File,
    mode: 'player_profile' | 'pro_benchmark',
    playerName?: string
  ): Promise<{ status: string; message_pt: string }> => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('mode', mode);
    if (playerName?.trim()) formData.append('player_name', playerName.trim());
    const res = await fetch('/api/intel/demos/upload', {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      throw new Error(`Upload ${res.status}: ${await res.text()}`);
    }
    return res.json();
  },

  sendCommand: (text: string, currentMapSlug?: string, currentSide?: SideType) =>
    request<CommandResponse>('/api/command', {
      method: 'POST',
      body: JSON.stringify({
        text,
        current_map_slug: currentMapSlug ?? null,
        current_side: currentSide ?? null,
        broadcast: true,
      }),
    }),

  getGsiState: () => request<GsiState>('/api/gsi/state'),

  uploadLineupImage: async (
    lineupId: number,
    slot: 'position' | 'aim' | 'result',
    file: File
  ): Promise<Lineup> => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`/api/lineups/${lineupId}/images/${slot}`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`Upload ${res.status}: ${text}`);
    }
    return res.json() as Promise<Lineup>;
  },

  // Phase 1 — Analytics Dashboard
  getAnalyticsDashboard: (playerName?: string, mapSlug?: string) => {
    const params = new URLSearchParams();
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    if (mapSlug?.trim()) params.set('map_slug', mapSlug.trim());
    const qs = params.toString();
    return request<Record<string, unknown>>(`/api/analytics/dashboard${qs ? `?${qs}` : ''}`);
  },

  // Phase 2 — Tactical Engine
  getTacticalSetups: (mapSlug?: string, side?: SideType) => {
    const params = new URLSearchParams();
    if (mapSlug) params.set('map_slug', mapSlug);
    if (side) params.set('side', side);
    const qs = params.toString();
    return request<Array<{ id: number; map_slug: string; side: SideType; name: string; roles: Array<{ role: string; position: string; utility: string }> }>>(
      `/api/tactical/setups${qs ? `?${qs}` : ''}`
    );
  },

  createTacticalSetup: (payload: {
    map_slug: string;
    side: SideType;
    name: string;
    roles: Array<{ role: string; position: string; utility: string }>;
  }) =>
    request<{ id: number; map_slug: string; side: SideType; name: string; roles: Array<{ role: string; position: string; utility: string }> }>(
      '/api/tactical/setups',
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  getTacticalRoutes: (mapSlug: string, side: SideType) =>
    request<{ map_slug: string; side: string; routes: Array<{ name: string; timing_sec: number; priority: string; waypoints: string[] }> }>(
      `/api/tactical/routes/${encodeURIComponent(mapSlug)}?side=${side}`
    ),

  getTacticalCombos: (mapSlug: string, site = 'A') =>
    request<{ map_slug: string; site: string; combos: Array<{ combo_name: string; sync_window_sec: number; grenades: Array<{ order: number; type: string; target: string }> }> }>(
      `/api/tactical/combos/${encodeURIComponent(mapSlug)}?site=${encodeURIComponent(site)}`
    ),

  simulateTeamEconomy: (balances: number[], side: SideType, lossStreak: number) =>
    request<{ side: string; total_money: number; avg_money: number; recommendation: string; next_loss_bonus: number }>(
      '/api/tactical/economy/team',
      { method: 'POST', body: JSON.stringify({ balances, side, loss_streak: lossStreak }) }
    ),

  getFutureEconomy: (currentAvgMoney: number, lossStreak: number, side: SideType) =>
    request<{ side: string; starting_avg: number; projections: Array<{ round_offset: number; loss_bonus: number; projected_avg_if_eco_and_lose: number; can_full_buy: boolean }> }>(
      `/api/tactical/economy/future?current_avg_money=${currentAvgMoney}&loss_streak=${lossStreak}&side=${side}`
    ),

  getMatchCenter: () => request<Record<string, unknown>>('/api/tactical/match-center'),

  // Phase 3 — FACEIT Intelligence
  getFaceitPlayer: (nickname: string) =>
    request<{ nickname: string; skill_level: number; faceit_elo: number; region: string; source: string; api_configured: boolean; error?: string }>(
      `/api/faceit/player/${encodeURIComponent(nickname)}`
    ),

  recommendFaceitVeto: (ourWinrates: Record<string, number>, enemyWinrates: Record<string, number>) =>
    request<{ recommended_picks: Array<{ map: string; edge: number; our_wr: number; enemy_wr: number }>; recommended_bans: Array<{ map: string; edge: number; our_wr: number; enemy_wr: number }> }>(
      '/api/faceit/veto',
      { method: 'POST', body: JSON.stringify({ our_winrates: ourWinrates, enemy_winrates: enemyWinrates }) }
    ),

  getFaceitBenchmarks: (kd: number, adr: number, hsPct: number, target = 'level_10') =>
    request<{ target_tier: string; benchmark: { kd: number; adr: number; hs_pct: number }; deltas: { kd: number; adr: number; hs_pct: number } }>(
      `/api/faceit/benchmarks?kd=${kd}&adr=${adr}&hs_pct=${hsPct}&target=${encodeURIComponent(target)}`
    ),

  // Phase 4 — AI Coaching
  getTrainingPlan: (kd: number, adr: number, hsPct: number, days = 7) =>
    request<{ days: number; schedule: Array<{ day: number; warmup: string; main_focus: string; demo_review: string }> }>(
      `/api/coaching/training-plan?kd=${kd}&adr=${adr}&hs_pct=${hsPct}&days=${days}`
    ),

  askDemoChat: (question: string, playerName?: string) =>
    request<{ question: string; player_name: string; answer: string }>(
      '/api/coaching/chat',
      { method: 'POST', body: JSON.stringify({ question, player_name: playerName || null }) }
    ),
};
