import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import { EconomyPanel } from './components/EconomyPanel';
import { LineupViewer } from './components/LineupViewer';
import { PostMatchCoach } from './components/PostMatchCoach';
import { TacticalRadar } from './components/TacticalRadar';
import { type ActiveView, TopBar } from './components/TopBar';
import { useCopilotSocket } from './hooks/useCopilotSocket';
import type {
  Callout,
  CommandResponse,
  EconomyRecommendation,
  GsiState,
  Lineup,
  MapSummary,
  SideType,
  UtilityType,
  WsEvent,
} from './types';

const FAVORITES_STORAGE_KEY = 'cs2_copilot_favorite_lineups';

function loadFavorites(): Set<number> {
  try {
    const raw = window.localStorage.getItem(FAVORITES_STORAGE_KEY);
    if (!raw) return new Set();
    const parsed = JSON.parse(raw) as unknown;
    if (Array.isArray(parsed)) {
      return new Set(parsed.filter((v): v is number => typeof v === 'number'));
    }
  } catch {
    // ignore storage errors
  }
  return new Set();
}

export default function App() {
  const [maps, setMaps] = useState<MapSummary[]>([]);
  const [selectedMap, setSelectedMap] = useState<string>('mirage');
  const [activeView, setActiveView] = useState<ActiveView>('nades');
  const [activeSide, setActiveSide] = useState<SideType>('TR');

  const [callouts, setCallouts] = useState<Callout[]>([]);
  const [selectedCallout, setSelectedCallout] = useState<Callout | null>(null);

  const [lineups, setLineups] = useState<Lineup[]>([]);
  const [selectedLineup, setSelectedLineup] = useState<Lineup | null>(null);
  const [lineupSideFilter, setLineupSideFilter] = useState<SideType | 'ALL'>('ALL');
  const [lineupUtilityFilter, setLineupUtilityFilter] = useState<UtilityType | 'ALL'>('ALL');
  const [lineupOrigin, setLineupOrigin] = useState<string>('ALL');
  const [lineupDestination, setLineupDestination] = useState<string>('ALL');
  const [lineupSearch, setLineupSearch] = useState('');

  const [favoriteIds, setFavoriteIds] = useState<Set<number>>(() => loadFavorites());
  const [favoritesOnly, setFavoritesOnly] = useState(false);

  const [gsiState, setGsiState] = useState<GsiState | null>(null);
  const [externalEconomyRec, setExternalEconomyRec] = useState<EconomyRecommendation | null>(null);
  const [commandFeedback, setCommandFeedback] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const toggleFavorite = useCallback((lineupId: number) => {
    setFavoriteIds((prev) => {
      const next = new Set(prev);
      if (next.has(lineupId)) {
        next.delete(lineupId);
      } else {
        next.add(lineupId);
      }
      try {
        window.localStorage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify(Array.from(next)));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  // Initial load: maps & GSI state
  useEffect(() => {
    api
      .getMaps()
      .then((data) => {
        setMaps(data);
        setApiError(null);
      })
      .catch(() => {
        setApiError(
          'Não foi possível ligar ao backend FastAPI em http://127.0.0.1:18420. Confirma que o servidor uvicorn está a correr.'
        );
      });

    api
      .getGsiState()
      .then((state) => {
        if (state.active) setGsiState(state);
      })
      .catch(() => {
        // ignore if backend offline
      });
  }, []);

  // Load callouts & lineups when selectedMap changes
  useEffect(() => {
    let cancelled = false;
    api
      .getCallouts(selectedMap)
      .then((data) => {
        if (cancelled) return;
        setCallouts(data);
        setSelectedCallout((prev) =>
          prev && prev.map_slug === selectedMap ? prev : data[0] ?? null
        );
      })
      .catch(() => {
        if (!cancelled) setCallouts([]);
      });

    api
      .getLineups({ map_slug: selectedMap })
      .then((data) => {
        if (cancelled) return;
        setLineups(data);
        setSelectedLineup((prev) =>
          prev && prev.map_slug === selectedMap ? prev : data[0] ?? null
        );
      })
      .catch(() => {
        if (!cancelled) setLineups([]);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedMap]);

  const applyCommandResult = useCallback((cmd: CommandResponse) => {
    setCommandFeedback(cmd.message_pt);
    if (cmd.resolved_map_slug) {
      setSelectedMap(cmd.resolved_map_slug);
    }
    if (cmd.callout) {
      setSelectedCallout(cmd.callout);
    }
    if (cmd.lineups && cmd.lineups.length > 0) {
      setActiveView('nades');
      setSelectedLineup(cmd.lineups[0]);
      setLineupSideFilter('ALL');
      setLineupUtilityFilter('ALL');
      setLineupOrigin('ALL');
      setLineupDestination('ALL');
      setLineupSearch('');
      setFavoritesOnly(false);
    }
  }, []);

  const handleWsEvent = useCallback(
    (event: WsEvent) => {
      const payload = event.payload;
      if (!payload) return;

      switch (event.type) {
        case 'MAP_SWITCHED':
          if (typeof payload.map_slug === 'string') {
            setSelectedMap(payload.map_slug);
          }
          break;
        case 'CALLOUT_HIGHLIGHTED': {
          const callout = payload as unknown as Callout;
          if (callout.map_slug) setSelectedMap(callout.map_slug);
          setSelectedCallout(callout);
          break;
        }
        case 'LINEUP_FOCUSED': {
          const lineup = payload as unknown as Lineup;
          if (lineup.map_slug) setSelectedMap(lineup.map_slug);
          setSelectedLineup(lineup);
          setLineups((prev) => prev.map((item) => (item.id === lineup.id ? lineup : item)));
          break;
        }
        case 'ECONOMY_UPDATED': {
          const rec = payload as unknown as EconomyRecommendation;
          setExternalEconomyRec(rec);
          break;
        }
        case 'GSI_UPDATE': {
          const state = payload as unknown as GsiState;
          setGsiState(state);
          if (state.map_slug) setSelectedMap(state.map_slug);
          if (state.side) setActiveSide(state.side);
          if (state.recommendation) setExternalEconomyRec(state.recommendation);
          break;
        }
        case 'COMMAND_RESULT': {
          applyCommandResult(payload as unknown as CommandResponse);
          break;
        }
      }
    },
    [applyCommandResult]
  );

  const wsStatus = useCopilotSocket(handleWsEvent);

  const handleSendCommand = async (text: string) => {
    try {
      const res = await api.sendCommand(text, selectedMap, activeSide);
      applyCommandResult(res);
    } catch (err) {
      setCommandFeedback(err instanceof Error ? err.message : 'Erro ao executar comando');
    }
  };

  // Lineups filtered by radar controls (side + utility + favorites)
  const radarFilteredLineups = useMemo(() => {
    return lineups.filter((lu) => {
      if (lineupSideFilter !== 'ALL' && lu.side !== lineupSideFilter) return false;
      if (lineupUtilityFilter !== 'ALL' && lu.utility_type !== lineupUtilityFilter) return false;
      if (favoritesOnly && !favoriteIds.has(lu.id)) return false;
      return true;
    });
  }, [lineups, lineupSideFilter, lineupUtilityFilter, favoritesOnly, favoriteIds]);

  const allDestinations = useMemo(() => {
    const set = new Set<string>();
    for (const lu of radarFilteredLineups) {
      if (lu.to_callout) set.add(lu.to_callout);
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [radarFilteredLineups]);

  const allOrigins = useMemo(() => {
    const set = new Set<string>();
    for (const lu of radarFilteredLineups) {
      if (
        lineupDestination !== 'ALL' &&
        lu.to_callout.toLowerCase() !== lineupDestination.toLowerCase()
      ) {
        continue;
      }
      if (lu.from_callout) set.add(lu.from_callout);
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [radarFilteredLineups, lineupDestination]);

  const filteredLineups = useMemo(() => {
    const q = lineupSearch.trim().toLowerCase();
    return radarFilteredLineups.filter((lu) => {
      if (
        lineupOrigin !== 'ALL' &&
        lu.from_callout.toLowerCase() !== lineupOrigin.toLowerCase()
      ) {
        return false;
      }
      if (
        lineupDestination !== 'ALL' &&
        lu.to_callout.toLowerCase() !== lineupDestination.toLowerCase()
      ) {
        return false;
      }
      if (
        q &&
        !lu.title.toLowerCase().includes(q) &&
        !lu.from_callout.toLowerCase().includes(q) &&
        !lu.to_callout.toLowerCase().includes(q) &&
        !lu.instructions_pt.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [radarFilteredLineups, lineupOrigin, lineupDestination, lineupSearch]);

  const mapFavoritesCount = useMemo(
    () => lineups.filter((lu) => favoriteIds.has(lu.id)).length,
    [lineups, favoriteIds]
  );

  const currentMapName =
    maps.find((m) => m.slug === selectedMap)?.name ?? selectedMap.toUpperCase();

  return (
    <div className="min-h-screen bg-[#07090e] text-slate-100 flex flex-col">
      <TopBar
        maps={maps}
        selectedMap={selectedMap}
        onSelectMap={(slug) => {
          setSelectedMap(slug);
          setLineupSearch('');
          setLineupOrigin('ALL');
          setLineupDestination('ALL');
        }}
        activeView={activeView}
        onChangeView={setActiveView}
        activeSide={activeSide}
        onToggleSide={setActiveSide}
        wsStatus={wsStatus}
        gsiState={gsiState}
        commandFeedback={commandFeedback}
        onSendCommand={handleSendCommand}
      />

      {apiError && (
        <div className="max-w-[1920px] w-full mx-auto px-4 pt-3">
          <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs font-mono">
            {apiError}
          </div>
        </div>
      )}

      {activeView === 'coach' ? (
        <main className="flex-1">
          <PostMatchCoach selectedMap={selectedMap} />
        </main>
      ) : activeView === 'economy' ? (
        <main className="flex-1 max-w-4xl w-full mx-auto p-4">
          <EconomyPanel
            mapSlug={selectedMap}
            side={activeSide}
            externalRecommendation={externalEconomyRec}
            gsiMoney={gsiState?.money ?? null}
            onJumpToSmokeDestination={(dest) => {
              setActiveView('nades');
              setLineupDestination(dest);
              setLineupOrigin('ALL');
              setLineupUtilityFilter('ALL');
              setLineupSideFilter('ALL');
              setLineupSearch('');
              const match = lineups.find(
                (lu) => lu.to_callout.toLowerCase() === dest.toLowerCase()
              );
              if (match) setSelectedLineup(match);
            }}
          />
        </main>
      ) : (
        /* Full-Height csnades.gg-Style Radar + Hero Lineup Showcase */
        <main className="flex-1 max-w-[1920px] w-full mx-auto p-4 grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          <div className="lg:col-span-7">
            <TacticalRadar
              mapSlug={selectedMap}
              mapName={currentMapName}
              callouts={callouts}
              lineups={radarFilteredLineups}
              allMapLineups={lineups}
              selectedCallout={selectedCallout}
              selectedLineup={selectedLineup}
              sideFilter={lineupSideFilter}
              onSideFilterChange={(side) => {
                setLineupSideFilter(side);
                setLineupDestination('ALL');
                setLineupOrigin('ALL');
              }}
              utilityFilter={lineupUtilityFilter}
              onUtilityFilterChange={(util) => {
                setLineupUtilityFilter(util);
                setLineupDestination('ALL');
                setLineupOrigin('ALL');
              }}
              favoritesOnly={favoritesOnly}
              onToggleFavoritesOnly={() => setFavoritesOnly((v) => !v)}
              favoritesCount={mapFavoritesCount}
              onSelectCallout={setSelectedCallout}
              onFilterLineupsByCallout={(calloutName) => {
                setLineupOrigin('ALL');
                setLineupDestination('ALL');
                setLineupSearch(calloutName);
                setLineupSideFilter('ALL');
                setLineupUtilityFilter('ALL');
              }}
              onSelectDestination={(toCallout, firstLineup) => {
                setLineupOrigin('ALL');
                setLineupDestination(toCallout);
                setLineupSearch('');
                setSelectedLineup(firstLineup);
              }}
              onSelectOriginLineup={(lu) => {
                setLineupOrigin(lu.from_callout);
                setLineupDestination(lu.to_callout);
                setSelectedLineup(lu);
              }}
            />
          </div>

          <div className="lg:col-span-5">
            <LineupViewer
              mapSlug={selectedMap}
              callouts={callouts}
              lineups={filteredLineups}
              allOrigins={allOrigins}
              selectedOrigin={lineupOrigin}
              onSelectOrigin={(orig) => {
                setLineupOrigin(orig);
                if (orig !== 'ALL') {
                  const match = radarFilteredLineups.find(
                    (lu) =>
                      lu.from_callout.toLowerCase() === orig.toLowerCase() &&
                      (lineupDestination === 'ALL' ||
                        lu.to_callout.toLowerCase() === lineupDestination.toLowerCase())
                  );
                  if (match) setSelectedLineup(match);
                }
              }}
              allDestinations={allDestinations}
              selectedDestination={lineupDestination}
              onSelectDestination={(dest) => {
                setLineupDestination(dest);
                setLineupOrigin('ALL');
                if (dest !== 'ALL') {
                  const match = radarFilteredLineups.find(
                    (lu) => lu.to_callout.toLowerCase() === dest.toLowerCase()
                  );
                  if (match) setSelectedLineup(match);
                }
              }}
              selectedLineup={selectedLineup}
              onSelectLineup={setSelectedLineup}
              onLineupUpdated={(updated) => {
                setSelectedLineup(updated);
                setLineups((prev) =>
                  prev.map((item) => (item.id === updated.id ? updated : item))
                );
              }}
              onLineupCreated={(created) => {
                setLineups((prev) => [created, ...prev]);
                setSelectedLineup(created);
                setLineupDestination('ALL');
                setLineupOrigin('ALL');
                setLineupUtilityFilter('ALL');
                setLineupSideFilter('ALL');
              }}
              favoriteIds={favoriteIds}
              onToggleFavorite={toggleFavorite}
              searchQuery={lineupSearch}
              onSearchQueryChange={setLineupSearch}
            />
          </div>
        </main>
      )}
    </div>
  );
}
