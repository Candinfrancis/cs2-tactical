import type {
  AiStatus,
  BackgroundJobInfo,
  Callout,
  CoachingReport,
  CommandResponse,
  DemoEventXY,
  SessionsFatigueResponse,
  DemoMistake,
  EconomyRecommendation,
  EconomyRequest,
  GsiState,
  Lineup,
  LocalDemoFile,
  MapSummary,
  MatchAnalysisResponse,
  MatchChatResponse,
  MatchCompareResponse,
  ProBenchmarkV2,
  ProMetaBenchmark,
  RoundReplayResponse,
  SideType,
  SimulationScenario,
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

  createLineup: (payload: {
    map_slug: string;
    title: string;
    side: SideType;
    utility_type: UtilityType;
    from_callout: string;
    to_callout: string;
    throw_type: Lineup['throw_type'];
    difficulty: Lineup['difficulty'];
    instructions_pt: string;
  }) =>
    request<Lineup>('/api/lineups', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  recommendEconomy: (payload: EconomyRequest, useAi = false) =>
    request<EconomyRecommendation>(`/api/economy/recommend?use_ai=${useAi ? 'true' : 'false'}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getProMeta: (mapSlug: string, side?: SideType) => {
    const qs = side ? `?side=${side}` : '';
    return request<ProMetaBenchmark[]>(`/api/intel/pro-meta/${encodeURIComponent(mapSlug)}${qs}`);
  },

  getAiStatus: () => request<AiStatus>('/api/intel/ai/status'),

  getAiModels: () =>
    request<{
      provider: string;
      active_model: string;
      models: Array<{ id: string; display_name: string }>;
    }>('/api/intel/ai/models'),

  setAiModel: (model: string) =>
    request<{ provider: string; active_model: string }>('/api/intel/ai/model', {
      method: 'POST',
      body: JSON.stringify({ model }),
    }),

  getCoachingReport: (mapSlug?: string, useAi = false) => {
    const params = new URLSearchParams();
    if (mapSlug) params.set('map_slug', mapSlug);
    params.set('use_ai', useAi ? 'true' : 'false');
    return request<CoachingReport>(`/api/intel/coaching/report?${params.toString()}`);
  },

  listLocalDemos: () => request<LocalDemoFile[]>('/api/intel/demos'),

  parsePendingDemos: (scope: 'all' | 'mine' | 'pro', playerName?: string, autoCoach = false) => {
    const params = new URLSearchParams({ scope });
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    if (autoCoach) params.set('auto_coach', 'true');
    return request<import('./types').ParsePendingResponse>(
      `/api/intel/demos/parse-pending?${params.toString()}`,
      { method: 'POST' }
    );
  },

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
  ): Promise<{ status: string; message_pt: string; job_id?: string; filename?: string }> => {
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

  getAnalyticsMatches: (mapSlug?: string, limit = 20) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (mapSlug?.trim()) params.set('map_slug', mapSlug.trim());
    return request<Array<{
      id: number;
      match_id_external: string;
      map_slug: string;
      result: string;
      score_us: number;
      score_them: number;
      total_rounds: number;
      source: string;
      demo_type?: string;
      analyzed_player?: string;
      parsed_at: string;
    }>>(`/api/analytics/matches?${params.toString()}`);
  },

  getAnalyticsTrends: (playerName?: string, limit = 20) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    return request<{
      player_name: string;
      matches_count: number;
      categories: Array<{
        key: string;
        label_pt: string;
        unit: string;
        current_avg: number;
        previous_avg: number;
        delta: number;
        direction: 'up' | 'down' | 'flat';
        points: Array<{ match_id: number; map_slug: string; value: number }>;
      }>;
    }>(`/api/analytics/trends?${params.toString()}`);
  },

  getAnalyticsHistory: (playerName?: string, limit = 15) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    return request<{
      player_name: string | null;
      matches_count?: number;
      win_rate_pct?: number;
      avg_kd?: number;
      avg_adr?: number;
      timeline?: Array<{
        match_id: number;
        map_slug: string;
        result: string;
        score?: string;
        score_us?: number;
        score_them?: number;
        kd: number;
        adr: number;
        hs_pct: number;
        played_at?: string;
      }>;
      matches?: Array<{
        match_id: number;
        map_slug: string;
        result: string;
        score?: string;
        score_us?: number;
        score_them?: number;
        kd: number;
        adr: number;
        hs_pct: number;
        parsed_at?: string;
      }>;
    }>(`/api/analytics/history?${params.toString()}`);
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

  // V2 — Personal Demo Comparison, Mistakes, Heatmaps & AI Match Coach
  getProBenchmarks: (mapSlug?: string, side?: SideType) => {
    const params = new URLSearchParams();
    if (mapSlug) params.set('map_slug', mapSlug);
    if (side) params.set('side', side);
    const qs = params.toString();
    return request<ProBenchmarkV2[]>(`/api/analytics/pro-benchmarks${qs ? `?${qs}` : ''}`);
  },

  getMatchCompare: (matchId: number, playerName?: string, signal?: AbortSignal) => {
    const params = new URLSearchParams();
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    const qs = params.toString();
    return request<MatchCompareResponse>(
      `/api/analytics/matches/${matchId}/compare${qs ? `?${qs}` : ''}`,
      { signal }
    );
  },

  getMatchMistakes: (matchId: number, severity?: string, signal?: AbortSignal) => {
    const params = new URLSearchParams();
    if (severity) params.set('severity', severity);
    const qs = params.toString();
    return request<DemoMistake[]>(
      `/api/analytics/matches/${matchId}/mistakes${qs ? `?${qs}` : ''}`,
      { signal }
    );
  },

  getAnalyticsSessions: (playerName?: string, daysLimit = 14) => {
    const params = new URLSearchParams({ days_limit: String(daysLimit) });
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    return request<SessionsFatigueResponse>(`/api/analytics/sessions?${params.toString()}`);
  },

  getMatchHeatmap: (
    matchId: number,
    eventType?: string,
    budgetTier?: string,
    timeWindow?: string,
    signal?: AbortSignal
  ) => {
    const params = new URLSearchParams();
    if (eventType) params.set('event_type', eventType);
    if (budgetTier && budgetTier !== 'ALL') params.set('budget_tier', budgetTier);
    if (timeWindow && timeWindow !== 'ALL') params.set('time_window', timeWindow);
    const qs = params.toString();
    return request<DemoEventXY[]>(
      `/api/analytics/matches/${matchId}/heatmap${qs ? `?${qs}` : ''}`,
      { signal }
    );
  },

  getMatchDuelFocus: (matchId: number, eventId: number, windowSec = 8) =>
    request<import('./types').DuelFocusResponse>(
      `/api/analytics/matches/${matchId}/duel-focus?event_id=${eventId}&window_sec=${windowSec}`
    ),

  analyzeMatchAi: (matchId: number, playerName?: string) => {
    const params = new URLSearchParams();
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    const qs = params.toString();
    return request<MatchAnalysisResponse>(
      `/api/coaching/matches/${matchId}/analyze${qs ? `?${qs}` : ''}`,
      { method: 'POST' }
    );
  },

  chatMatchAi: (matchId: number, question: string, playerName?: string) =>
    request<MatchChatResponse>(`/api/coaching/matches/${matchId}/chat`, {
      method: 'POST',
      body: JSON.stringify({ question, player_name: playerName?.trim() || null }),
    }),

  streamMatchChatAi: async (
    matchId: number,
    question: string,
    playerName: string | undefined,
    onDelta: (delta: string) => void,
    onDone?: (rounds?: number[]) => void
  ): Promise<void> => {
    const res = await fetch(`/api/coaching/matches/${matchId}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, player_name: playerName?.trim() || null }),
    });
    if (!res.ok || !res.body) {
      throw new Error(`HTTP ${res.status}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop() ?? '';
      for (const block of lines) {
        const dataLine = block
          .split('\n')
          .find((l) => l.startsWith('data:'));
        if (!dataLine) continue;
        try {
          const parsed = JSON.parse(dataLine.slice(5).trim()) as {
            delta?: string;
            done?: boolean;
            referenced_rounds?: number[];
            error?: string;
          };
          if (parsed.error) throw new Error(parsed.error);
          if (parsed.delta) onDelta(parsed.delta);
          if (parsed.done && onDone) onDone(parsed.referenced_rounds);
        } catch {
          // ignore partial JSON frames
        }
      }
    }
  },

  getJobs: () => request<BackgroundJobInfo[]>('/api/intel/jobs'),

  getWatcherStatus: () =>
    request<{
      active: boolean;
      watch_dirs: string[];
      supported_extensions: string[];
      seen_files_count: number;
    }>('/api/intel/watcher/status'),

  getDemosStorage: () =>
    request<{
      storage_mode: string;
      total_mb: number;
      mine_mb: number;
      pro_mb: number;
      raw_dem_count: number;
      raw_dem_mb: number;
      compressed_count: number;
      compressed_mb: number;
      estimated_reclaimable_mb: number;
    }>('/api/intel/demos/storage'),

  optimizeDemosStorage: (action: 'compress_zst' | 'db_only' = 'compress_zst') =>
    request<{
      action: string;
      processed_files: number;
      freed_mb: number;
    }>(`/api/intel/demos/optimize?action=${encodeURIComponent(action)}`, {
      method: 'POST',
    }),

  getRoundReplay: (matchId: number, roundNum: number) =>
    request<RoundReplayResponse>(`/api/analytics/matches/${matchId}/rounds/${roundNum}/replay`),

  getMatchPracticeCfg: (matchId: number) =>
    request<{
      match_id: number;
      map_slug: string;
      filename: string;
      cfg_text: string;
      console_one_liner: string;
    }>(`/api/coaching/matches/${matchId}/practice-cfg`),

  getPracticeLineupCfg: (utilityId: number) =>
    request<{
      utility_id: number;
      map_slug: string;
      utility_type: string;
      callout_from: string;
      callout_to: string;
      has_setpos: boolean;
      filename: string;
      cfg_text: string;
      console_one_liner: string;
    }>(`/api/coaching/practice-lineup/${utilityId}`),

  submitCoachingFeedback: (payload: {
    match_id?: number;
    player_name: string;
    map_slug: string;
    target_type: 'match_review' | 'simulation' | 'mistake';
    target_ref?: string;
    rating: 1 | -1;
    comment_pt?: string;
    context_snippet?: string;
  }) =>
    request<{ id: number; rating: number; cache_cleared: boolean }>('/api/coaching/feedback', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listCoachingFeedback: (playerName?: string, mapSlug?: string) => {
    const params = new URLSearchParams();
    if (playerName?.trim()) params.set('player_name', playerName.trim());
    if (mapSlug?.trim()) params.set('map_slug', mapSlug.trim());
    const qs = params.toString();
    return request<
      Array<{
        id: number;
        match_id: number | null;
        player_name: string;
        map_slug: string;
        target_type: string;
        rating: number;
        comment_pt: string;
        created_at: string;
      }>
    >(`/api/coaching/feedback${qs ? `?${qs}` : ''}`);
  },

  deleteCoachingFeedback: (feedbackId: number) =>
    request<{ deleted: boolean; id: number }>(`/api/coaching/feedback/${feedbackId}`, {
      method: 'DELETE',
    }),

  simulateMatchImprovement: (
    matchId: number,
    payload: {
      round_num: number;
      callout: string;
      improvement_text: string;
      improvement_key?: string;
      player_name?: string;
      budget_override?: string;
      weapon_override?: string;
      force_refresh?: boolean;
    }
  ) =>
    request<SimulationScenario>(`/api/coaching/matches/${matchId}/simulate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
