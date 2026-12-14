import type {
  Callout,
  CommandResponse,
  EconomyRecommendation,
  EconomyRequest,
  GsiState,
  Lineup,
  MapSummary,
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

  recommendEconomy: (payload: EconomyRequest) =>
    request<EconomyRecommendation>('/api/economy/recommend', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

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
};
