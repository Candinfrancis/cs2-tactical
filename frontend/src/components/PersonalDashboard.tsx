import { useEffect, useState } from 'react';
import { api } from '../api';
import type { ProBenchmarkV2, SessionsFatigueResponse } from '../types';

interface PersonalDashboardProps {
  selectedMap: string;
  playerName: string;
  refreshVersion?: number;
  onOpenMatch: (matchId: number) => void;
  onNavigateDemos: () => void;
}

interface HistoryMatch {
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
  parsed_at?: string;
}

interface MatchRow {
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
}

interface TrendCategory {
  key: string;
  label_pt: string;
  unit: string;
  current_avg: number;
  previous_avg: number;
  delta: number;
  direction: 'up' | 'down' | 'flat';
  points: Array<{ match_id: number; map_slug: string; value: number }>;
}

export function PersonalDashboard({
  selectedMap,
  playerName,
  refreshVersion = 0,
  onOpenMatch,
  onNavigateDemos,
}: PersonalDashboardProps) {
  const [matches, setMatches] = useState<MatchRow[]>([]);
  const [history, setHistory] = useState<HistoryMatch[]>([]);
  const [benchmarks, setBenchmarks] = useState<ProBenchmarkV2[]>([]);
  const [trends, setTrends] = useState<TrendCategory[]>([]);
  const [sessionsData, setSessionsData] = useState<SessionsFatigueResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      api.getAnalyticsMatches(undefined, 20),
      api.getAnalyticsHistory(playerName || undefined, 12),
      api.getProBenchmarks(selectedMap),
      api.getAnalyticsTrends(playerName || undefined, 20).catch(() => ({ categories: [] })),
      api.getAnalyticsSessions(playerName || undefined, 14).catch(() => null),
    ])
      .then(([mRows, hist, proRows, trendRes, sessRes]) => {
        if (!active) return;
        setMatches(mRows);
        const rawHist = hist.timeline ?? hist.matches ?? [];
        setHistory(rawHist);
        setBenchmarks(proRows);
        setTrends(trendRes.categories ?? []);
        setSessionsData(sessRes);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Erro ao carregar dashboard');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedMap, playerName, refreshVersion]);

  const myMatches = matches.filter((m) => (m.demo_type ?? 'mine') === 'mine');
  const wins = myMatches.filter((m) => m.result === 'WIN').length;
  const winRate = myMatches.length > 0 ? Math.round((wins / myMatches.length) * 100) : 0;

  const avgAdr =
    history.length > 0
      ? Number((history.reduce((acc, m) => acc + (m.adr || 0), 0) / history.length).toFixed(1))
      : 0;
  const avgKd =
    history.length > 0
      ? Number((history.reduce((acc, m) => acc + (m.kd || 0), 0) / history.length).toFixed(2))
      : 0;
  const avgHs =
    history.length > 0
      ? Number((history.reduce((acc, m) => acc + (m.hs_pct || 0), 0) / history.length).toFixed(1))
      : 0;

  const proAvg = benchmarks.length
    ? {
        adr: Number(
          (benchmarks.reduce((a, b) => a + b.avg_adr, 0) / benchmarks.length).toFixed(1)
        ),
        kd: Number(
          (benchmarks.reduce((a, b) => a + b.avg_kd, 0) / benchmarks.length).toFixed(2)
        ),
        hs: Number(
          (benchmarks.reduce((a, b) => a + b.avg_hs_pct, 0) / benchmarks.length).toFixed(1)
        ),
        samples: benchmarks.reduce((a, b) => a + b.sample_demos, 0),
      }
    : { adr: 81.0, kd: 1.1, hs: 52.0, samples: 0 };

  const renderCompareBar = (label: string, you: number, pro: number, unit = '') => {
    const maxVal = Math.max(you, pro, 1) * 1.15;
    const youPct = Math.min(100, Math.round((you / maxVal) * 100));
    const proPct = Math.min(100, Math.round((pro / maxVal) * 100));
    const delta = Number((you - pro).toFixed(2));
    const positive = delta >= 0;

    return (
      <div key={label} className="space-y-1.5">
        <div className="flex items-center justify-between text-xs">
          <span className="font-semibold text-slate-200">{label}</span>
          <div className="flex items-center gap-3 font-mono">
            <span className="text-sky-300">
              Tu: {you}
              {unit}
            </span>
            <span className="text-amber-300">
              Pro: {pro}
              {unit}
            </span>
            <span className={positive ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
              {positive ? `+${delta}` : delta}
              {unit}
            </span>
          </div>
        </div>
        <div className="space-y-1">
          <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full bg-sky-500 rounded-full transition-all"
              style={{ width: `${youPct}%` }}
            />
          </div>
          <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full bg-amber-400/80 rounded-full transition-all"
              style={{ width: `${proPct}%` }}
            />
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {error && (
        <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs font-mono">
          {error}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[
          { label: 'Demos Analisadas', value: String(myMatches.length), accent: 'text-white' },
          { label: 'Win Rate', value: `${winRate}%`, accent: 'text-emerald-400' },
          { label: 'ADR Médio', value: String(avgAdr || '—'), accent: 'text-sky-400' },
          { label: 'K/D Médio', value: String(avgKd || '—'), accent: 'text-amber-300' },
          { label: 'HS % Médio', value: avgHs ? `${avgHs}%` : '—', accent: 'text-purple-300' },
        ].map((kpi) => (
          <div
            key={kpi.label}
            className="rounded-xl bg-[#0e131e] border border-slate-800 p-3.5"
          >
            <p className="text-[11px] uppercase tracking-wider text-slate-400">{kpi.label}</p>
            <p className={`text-2xl font-black mt-1 font-mono ${kpi.accent}`}>{kpi.value}</p>
          </div>
        ))}
      </div>

      {/* Evolution + Tu vs Pro */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Evolution Chart */}
        <div className="xl:col-span-6 rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-white">Evolução (ADR por Partida)</h2>
              <p className="text-xs text-slate-400">
                {playerName ? `Jogador: ${playerName}` : 'Todas as demos pessoais analisadas'}
              </p>
            </div>
            <button
              type="button"
              onClick={onNavigateDemos}
              className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-bold text-white transition"
            >
              + Carregar Demo
            </button>
          </div>

          {loading ? (
            <div className="h-36 flex items-center justify-center text-xs text-slate-500">
              A carregar histórico...
            </div>
          ) : history.length === 0 ? (
            <div className="h-36 flex flex-col items-center justify-center text-center text-xs text-slate-400 border border-dashed border-slate-800 rounded-lg p-4">
              <p>Ainda não existem partidas pessoais analisadas.</p>
              <button
                type="button"
                onClick={onNavigateDemos}
                className="mt-2 text-sky-400 hover:underline font-semibold"
              >
                Importar a tua primeira demo (.dem / .dem.gz) →
              </button>
            </div>
          ) : (
            <div className="h-36 flex items-end gap-2 pt-4">
              {history.map((m) => {
                const heightPct = Math.min(100, Math.max(12, Math.round((m.adr / 130) * 100)));
                const barColor =
                  m.result === 'WIN'
                    ? 'bg-emerald-500/80 hover:bg-emerald-400'
                    : m.result === 'LOSS'
                      ? 'bg-rose-500/80 hover:bg-rose-400'
                      : 'bg-sky-500/80 hover:bg-sky-400';
                return (
                  <button
                    key={m.match_id}
                    type="button"
                    onClick={() => onOpenMatch(m.match_id)}
                    title={`${m.map_slug.toUpperCase()} (${m.score ?? `${m.score_us ?? 0}-${m.score_them ?? 0}`}) | ADR ${m.adr} | K/D ${m.kd}`}
                    className="flex-1 flex flex-col items-center gap-1 group h-full justify-end"
                  >
                    <span className="text-[10px] font-mono text-slate-400 group-hover:text-white">
                      {Math.round(m.adr)}
                    </span>
                    <div
                      className={`w-full rounded-t-md transition-all ${barColor}`}
                      style={{ height: `${heightPct}%` }}
                    />
                    <span className="text-[10px] text-slate-500 truncate max-w-full">
                      {m.map_slug.slice(0, 3).toUpperCase()}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Tu vs Pro Comparison */}
        <div className="xl:col-span-6 rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-white">
                Tu vs. Pros — {selectedMap.toUpperCase()}
              </h2>
              <p className="text-xs text-slate-400">
                Referência: {proAvg.samples > 0 ? `${proAvg.samples} demos Pro analisadas` : 'Benchmark base FACEIT Lvl 10 / Pro'}
              </p>
            </div>
          </div>
          <div className="space-y-3 pt-1">
            {renderCompareBar('ADR (Dano / Ronda)', avgAdr, proAvg.adr)}
            {renderCompareBar('K/D Ratio', avgKd, proAvg.kd)}
            {renderCompareBar('Headshot %', avgHs, proAvg.hs, '%')}
          </div>
        </div>
      </div>

      {/* Category Trends */}
      {trends.length > 0 && (
        <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-white">
                Tendência Multi-Partida por Categoria
              </h2>
              <p className="text-xs text-slate-400">
                Evolução recente (últimas 5 demos vs anteriores) para {playerName || 'ti'}
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {trends.map((cat) => {
              const deltaCls =
                cat.direction === 'up'
                  ? 'text-emerald-300 bg-emerald-500/15 border-emerald-500/30'
                  : cat.direction === 'down'
                    ? 'text-rose-300 bg-rose-500/15 border-rose-500/30'
                    : 'text-slate-300 bg-slate-800 border-slate-700';
              const vals = cat.points.map((p) => p.value);
              const minV = Math.min(...vals, 0);
              const maxV = Math.max(...vals, 1);
              const span = Math.max(0.01, maxV - minV);
              const polyPts = cat.points
                .map((p, idx) => {
                  const x = cat.points.length <= 1 ? 50 : (idx / (cat.points.length - 1)) * 100;
                  const y = 26 - ((p.value - minV) / span) * 22;
                  return `${x.toFixed(1)},${y.toFixed(1)}`;
                })
                .join(' ');
              return (
                <div
                  key={cat.key}
                  className="rounded-lg bg-[#090d16] border border-slate-800 p-3 space-y-2"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-[11px] font-bold text-slate-300">{cat.label_pt}</span>
                    <span className={`px-1.5 py-0.5 rounded border text-[10px] font-mono font-bold ${deltaCls}`}>
                      {cat.delta >= 0 ? `+${cat.delta}` : cat.delta}{cat.unit}
                    </span>
                  </div>
                  <div className="text-lg font-black font-mono text-white">
                    {cat.current_avg}{cat.unit}
                  </div>
                  {cat.points.length >= 2 && (
                    <svg viewBox="0 0 100 30" className="w-full h-7 overflow-visible">
                      <polyline
                        fill="none"
                        stroke={cat.direction === 'down' ? '#fb7185' : '#34d399'}
                        strokeWidth="2"
                        points={polyPts}
                      />
                    </svg>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Sessions & Fatigue Detection */}
      {sessionsData && sessionsData.sessions.length > 0 && (
        <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-white">Sessões &amp; Fadiga por Dia</h2>
              <p className="text-[11px] text-slate-400">
                Jogos 1–2 ({sessionsData.comparison.early_games_count}): CS{' '}
                <span className="text-slate-200 font-mono">
                  {sessionsData.comparison.early_counter_strafe_pct}%
                </span>{' '}
                | TTD{' '}
                <span className="text-slate-200 font-mono">
                  {sessionsData.comparison.early_ttd_ms}ms
                </span>{' '}
                • Jogo 3+ ({sessionsData.comparison.late_games_count}): CS{' '}
                <span className="text-slate-200 font-mono">
                  {sessionsData.comparison.late_counter_strafe_pct}%
                </span>{' '}
                | TTD{' '}
                <span className="text-slate-200 font-mono">
                  {sessionsData.comparison.late_ttd_ms}ms
                </span>
              </p>
            </div>
            {sessionsData.fatigue_detected && (
              <span className="px-2.5 py-1 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-300 text-[11px] font-semibold">
                {sessionsData.alert_pt}
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            {sessionsData.sessions.slice(0, 6).map((sess) => (
              <div
                key={sess.session_day}
                className="rounded-lg bg-[#080b12] border border-slate-800/80 p-3 space-y-1.5 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-white font-mono">{sess.session_day}</span>
                  <span className="text-[11px] text-slate-400">
                    {sess.games_count} jogos ({sess.wins}V)
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>ADR {sess.avg_adr}</span>
                  <span>CS {sess.avg_counter_strafe_pct}%</span>
                  <span>TTD {sess.avg_ttd_ms}ms</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recent Matches List */}
      <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-white">As Minhas Partidas Analisadas</h2>
          <span className="text-xs text-slate-400">{myMatches.length} registadas</span>
        </div>

        {myMatches.length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center">
            Nenhuma partida pessoal na base de dados. Vai a &quot;Minhas Demos&quot; para analisar um ficheiro .dem.
          </p>
        ) : (
          <div className="divide-y divide-slate-800/80">
            {myMatches.map((m) => (
              <div
                key={m.id}
                className="py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="flex items-center gap-3">
                  <span
                    className={`px-2 py-0.5 rounded font-bold uppercase text-[10px] ${
                      m.demo_type === 'pro'
                        ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                        : 'bg-sky-500/20 text-sky-300 border border-sky-500/30'
                    }`}
                  >
                    {m.demo_type === 'pro' ? 'PRO' : 'MINHA'}
                  </span>
                  <span className="font-bold text-white uppercase">{m.map_slug}</span>
                  <span className="font-mono text-slate-300">
                    {m.score_us}-{m.score_them}
                  </span>
                  <span
                    className={`font-bold ${
                      m.result === 'WIN'
                        ? 'text-emerald-400'
                        : m.result === 'LOSS'
                          ? 'text-rose-400'
                          : 'text-slate-400'
                    }`}
                  >
                    {m.result}
                  </span>
                  {m.analyzed_player && (
                    <span className="text-slate-400">({m.analyzed_player})</span>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => onOpenMatch(m.id)}
                  className="px-3 py-1 rounded-lg bg-slate-800 hover:bg-sky-600 text-slate-200 hover:text-white font-semibold transition"
                >
                  Abrir Análise &amp; Coach IA →
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
