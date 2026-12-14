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
};
