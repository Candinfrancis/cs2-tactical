import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from './api';
import { ErrorBoundary } from './components/ErrorBoundary';
import { PersonalDashboard } from './components/PersonalDashboard';
import { TacticalRadar } from './components/TacticalRadar';
import { type ActiveView, TopBar } from './components/TopBar';
import { useCopilotSocket } from './hooks/useCopilotSocket';
import type { Callout, MapSummary, MatchCategoryFeedback, WsEvent } from './types';

const MatchDetailCoach = lazy(() =>
  import('./components/MatchDetailCoach').then((m) => ({ default: m.MatchDetailCoach }))
);
const DemoLibraryManager = lazy(() =>
  import('./components/DemoLibraryManager').then((m) => ({ default: m.DemoLibraryManager }))
);

interface AutoCoachNotice {
  match_id: number;
  map_slug: string;
  player_name: string;
  overall_gap_score: number;
  summary_pt: string;
  categories: MatchCategoryFeedback[];
}

export default function App() {
  const queryClient = useQueryClient();
  const [maps, setMaps] = useState<MapSummary[]>([]);
  const [selectedMap, setSelectedMap] = useState<string>('mirage');
  const [activeView, setActiveView] = useState<ActiveView>('dashboard');
  const [playerName, setPlayerName] = useState<string>(() => {
    try {
      const saved = window.localStorage.getItem('cs2_coach_player_name');
      return saved && saved.trim() ? saved : 'XGundiX';
    } catch {
      return 'XGundiX';
    }
  });
  const [callouts, setCallouts] = useState<Callout[]>([]);
  const [selectedMatchId, setSelectedMatchId] = useState<number | null>(null);
  const [lastJobNotice, setLastJobNotice] = useState<string | null>(null);
  const [autoCoachNotice, setAutoCoachNotice] = useState<AutoCoachNotice | null>(null);
  const [dataVersion, setDataVersion] = useState(0);
  const [apiError, setApiError] = useState<string | null>(null);

  const handlePlayerNameChange = (name: string) => {
    setPlayerName(name);
    try {
      window.localStorage.setItem('cs2_coach_player_name', name);
    } catch {
      // ignore storage errors
    }
  };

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
  }, []);

  useEffect(() => {
    api
      .getCallouts(selectedMap)
      .then(setCallouts)
      .catch(() => setCallouts([]));
  }, [selectedMap]);

  const handleWsEvent = useCallback((event: WsEvent) => {
    if (event.type === 'JOB_UPDATED' && event.payload) {
      const status = String(event.payload.status ?? '');
      setLastJobNotice(`Background Job ${event.payload.id}: ${status}`);
      const res = event.payload.result as Record<string, unknown> | undefined;
      if (status === 'COMPLETED') {
        setDataVersion((v) => v + 1);
        queryClient.invalidateQueries();
        if (res?.auto_coach) {
          setAutoCoachNotice(res.auto_coach as AutoCoachNotice);
        }
      }
    }
  }, [queryClient]);

  const wsStatus = useCopilotSocket(handleWsEvent);
  const currentMapName =
    maps.find((m) => m.slug === selectedMap)?.name ?? selectedMap.toUpperCase();

  return (
    <div className="min-h-screen bg-[#07090e] text-slate-100 flex flex-col">
      <TopBar
        activeView={activeView}
        onChangeView={setActiveView}
        wsStatus={wsStatus}
        playerName={playerName}
        onPlayerNameChange={handlePlayerNameChange}
      />

      {apiError && (
        <div className="max-w-[1920px] w-full mx-auto px-4 pt-3">
          <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs font-mono">
            {apiError}
          </div>
        </div>
      )}

      {lastJobNotice && (
        <div className="max-w-[1920px] w-full mx-auto px-4 pt-2">
          <div className="p-2 rounded-lg bg-sky-500/10 border border-sky-500/30 text-sky-300 text-xs font-mono">
            {lastJobNotice}
          </div>
        </div>
      )}

      {autoCoachNotice && (
        <div className="max-w-[1920px] w-full mx-auto px-4 pt-2">
          <div className="p-3.5 rounded-xl bg-emerald-950/30 border border-emerald-500/40 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-bold uppercase">
                  Auto-Coach Pós-Upload
                </span>
                <span className="text-xs font-bold text-white">
                  {autoCoachNotice.map_slug.toUpperCase()} • {autoCoachNotice.player_name} • Gap Score{' '}
                  {autoCoachNotice.overall_gap_score}/100
                </span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedMatchId(autoCoachNotice.match_id);
                    setActiveView('coach');
                    setAutoCoachNotice(null);
                  }}
                  className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-bold transition"
                >
                  Ver Análise Completa no Coach IA →
                </button>
                <button
                  type="button"
                  onClick={() => setAutoCoachNotice(null)}
                  className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px]"
                >
                  Fechar
                </button>
              </div>
            </div>
            <p className="text-xs text-slate-200">{autoCoachNotice.summary_pt}</p>
            {autoCoachNotice.categories?.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {autoCoachNotice.categories.map((cat) => (
                  <span
                    key={cat.name}
                    className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                      cat.status === 'BOM'
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                        : cat.status === 'MELHORAR'
                          ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                          : 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                    }`}
                  >
                    {cat.name}: {cat.status} — {cat.tip_pt}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Map Selector Pill Strip */}
      <div className="border-b border-slate-800/70 bg-[#090c13]">
        <div className="max-w-[1920px] mx-auto px-4 py-1.5 flex items-center gap-1.5 overflow-x-auto">
          {maps.map((m) => {
            const isActive = m.slug === selectedMap;
            return (
              <button
                key={m.slug}
                type="button"
                onClick={() => setSelectedMap(m.slug)}
                className={`px-3 py-1 rounded-lg text-xs font-bold transition border ${
                  isActive
                    ? 'bg-white text-slate-950 border-white shadow'
                    : 'bg-[#111622] text-slate-300 border-slate-800 hover:border-slate-600'
                }`}
              >
                {m.name}
              </button>
            );
          })}
        </div>
      </div>

      <ErrorBoundary>
        <Suspense fallback={<div className="p-6 text-xs text-slate-400 font-mono">A carregar vista...</div>}>
          {activeView === 'dashboard' && (
            <main className="flex-1 max-w-[1920px] w-full mx-auto p-4 grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
              <div className="lg:col-span-4">
                <TacticalRadar mapSlug={selectedMap} mapName={currentMapName} callouts={callouts} />
              </div>
              <div className="lg:col-span-8">
                <PersonalDashboard
                  selectedMap={selectedMap}
                  playerName={playerName}
                  refreshVersion={dataVersion}
                  onOpenMatch={(matchId) => {
                    setSelectedMatchId(matchId);
                    setActiveView('coach');
                  }}
                  onNavigateDemos={() => setActiveView('my-demos')}
                />
              </div>
            </main>
          )}

          {activeView === 'coach' && (
            <main className="flex-1">
              <MatchDetailCoach
                matchId={selectedMatchId}
                playerName={playerName}
                refreshVersion={dataVersion}
                onSelectMatch={setSelectedMatchId}
              />
            </main>
          )}

          {activeView === 'my-demos' && (
            <main className="flex-1">
              <DemoLibraryManager
                mode="mine"
                playerName={playerName}
                selectedMap={selectedMap}
                lastJobNotice={lastJobNotice}
                onOpenMatch={(matchId) => {
                  setSelectedMatchId(matchId);
                  setActiveView('coach');
                }}
              />
            </main>
          )}

          {activeView === 'pro-library' && (
            <main className="flex-1">
              <DemoLibraryManager
                mode="pro"
                playerName={playerName}
                selectedMap={selectedMap}
                lastJobNotice={lastJobNotice}
                onOpenMatch={(matchId) => {
                  setSelectedMatchId(matchId);
                  setActiveView('coach');
                }}
              />
            </main>
          )}
        </Suspense>
      </ErrorBoundary>
    </div>
  );
}
