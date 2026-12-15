import { useEffect, useState } from 'react';
import { api } from '../api';
import { TacticalSimulatorModal } from './TacticalSimulatorModal';
import type {
  Callout,
  DemoEventXY,
  DemoMistake,
  DuelFocusResponse,
  MatchAnalysisResponse,
  MatchCompareResponse,
} from '../types';

interface MatchDetailCoachProps {
  matchId: number | null;
  playerName: string;
  onSelectMatch: (matchId: number) => void;
}

interface MatchOption {
  id: number;
  map_slug: string;
  score_us: number;
  score_them: number;
  result: string;
  demo_type?: string;
}

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
  rounds?: number[];
}

function fovConePath(x: number, y: number, yawDeg: number, fovDeg = 86, radius = 9.5): string {
  // Source 2 +Y is North, SVG +Y is South -> negate yaw
  const centerRad = (-yawDeg * Math.PI) / 180;
  const halfRad = ((fovDeg / 2) * Math.PI) / 180;
  const x1 = x + Math.cos(centerRad - halfRad) * radius;
  const y1 = y + Math.sin(centerRad - halfRad) * radius;
  const x2 = x + Math.cos(centerRad + halfRad) * radius;
  const y2 = y + Math.sin(centerRad + halfRad) * radius;
  return `M ${x} ${y} L ${x1.toFixed(2)} ${y1.toFixed(2)} A ${radius} ${radius} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)} Z`;
}

export function MatchDetailCoach({
  matchId,
  playerName,
  onSelectMatch,
}: MatchDetailCoachProps) {
  const [matches, setMatches] = useState<MatchOption[]>([]);
  const [demoFilter, setDemoFilter] = useState<'mine' | 'pro'>('mine');
  const [matchPlayerOverride, setMatchPlayerOverride] = useState<string | null>(null);
  const [compare, setCompare] = useState<MatchCompareResponse | null>(null);
  const [mistakes, setMistakes] = useState<DemoMistake[]>([]);
  const [heatmapPoints, setHeatmapPoints] = useState<DemoEventXY[]>([]);
  const [analysis, setAnalysis] = useState<MatchAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<string>('ALL');
  const [showKills, setShowKills] = useState(true);
  const [showDeaths, setShowDeaths] = useState(true);
  const [showUtility, setShowUtility] = useState(false);
  const [showCallouts, setShowCallouts] = useState(true);
  const [budgetFilter, setBudgetFilter] = useState<'ALL' | 'FULL_BUY' | 'HALF_BUY' | 'FORCE_BUY' | 'ECO'>('ALL');
  const [timeFilter, setTimeFilter] = useState<'ALL' | 'EARLY_20S' | 'MID_ROUND' | 'LATE_ROUND'>('ALL');
  const [mapCallouts, setMapCallouts] = useState<Callout[]>([]);
  const [onlySelectedPlayer, setOnlySelectedPlayer] = useState(true);

  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [simTarget, setSimTarget] = useState<{
    roundNum: number;
    callout: string;
    improvementText: string;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getAnalyticsMatches(undefined, 50)
      .then((rows) => {
        setMatches(rows);
        if (matchId !== null) {
          const found = rows.find((r) => r.id === matchId);
          if (found) {
            setDemoFilter((found.demo_type ?? 'mine') === 'pro' ? 'pro' : 'mine');
          }
        } else if (rows.length > 0) {
          const preferred = rows.find((r) => (r.demo_type ?? 'mine') === 'mine') ?? rows[0];
          setDemoFilter((preferred.demo_type ?? 'mine') === 'pro' ? 'pro' : 'mine');
          onSelectMatch(preferred.id);
        }
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const effectivePlayer = (matchPlayerOverride ?? playerName).trim();

  useEffect(() => {
    setMatchPlayerOverride(null);
    setDuelFocus(null);
  }, [matchId]);

  useEffect(() => {
    if (matchId === null) return;
    let active = true;
    setLoading(true);
    setAnalysis(null);
    setChatMessages([]);
    setError(null);

    Promise.all([
      api.getMatchCompare(matchId, effectivePlayer || undefined),
      api.getMatchMistakes(matchId),
      api.getMatchHeatmap(matchId),
    ])
      .then(([comp, mList, xyList]) => {
        if (!active) return;
        setCompare(comp);
        setMistakes(mList);
        setHeatmapPoints(xyList);
        api.getCallouts(comp.map_slug).then((c) => {
          if (active) setMapCallouts(c);
        }).catch(() => {});
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Erro ao carregar detalhes da demo');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [matchId, effectivePlayer]);

  const handleRunAnalysis = async () => {
    if (matchId === null) return;
    setAnalyzing(true);
    setError(null);
    try {
      const res = await api.analyzeMatchAi(matchId, effectivePlayer || undefined);
      setAnalysis(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao gerar análise IA');
    } finally {
      setAnalyzing(false);
    }
  };

  const [fbComment, setFbComment] = useState('');
  const [fbStatus, setFbStatus] = useState<string | null>(null);
  const [duelFocus, setDuelFocus] = useState<DuelFocusResponse | null>(null);
  const [duelLoading, setDuelLoading] = useState(false);

  const handleOpenDuelFocus = async (eventId: number) => {
    if (matchId === null) return;
    setDuelLoading(true);
    try {
      const res = await api.getMatchDuelFocus(matchId, eventId);
      setDuelFocus(res);
    } catch {
      // ignore
    } finally {
      setDuelLoading(false);
    }
  };
  const [learnedRules, setLearnedRules] = useState<
    Array<{ id: number; rating: number; comment_pt: string; map_slug: string; target_type: string }>
  >([]);

  const refreshFeedback = () => {
    api
      .listCoachingFeedback(effectivePlayer || undefined)
      .then((rows) => setLearnedRules(rows.filter((r) => r.comment_pt.trim().length > 0)))
      .catch(() => {});
  };

  useEffect(() => {
    refreshFeedback();
  }, [effectivePlayer]);

  const handleSubmitReviewFeedback = async (rating: 1 | -1) => {
    if (!analysis) return;
    try {
      await api.submitCoachingFeedback({
        match_id: analysis.match_id,
        player_name: analysis.player_name || effectivePlayer || 'XGundiX',
        map_slug: analysis.map_slug,
        target_type: 'match_review',
        rating,
        comment_pt: fbComment.trim(),
        context_snippet: analysis.summary_pt,
      });
      setFbComment('');
      setFbStatus(
        rating === 1
          ? 'Feedback positivo guardado!'
          : 'Feedback guardado! Cache limpa — clica em Gerar Resumo IA para aplicar.'
      );
      refreshFeedback();
    } catch {
      setFbStatus('Erro ao guardar feedback.');
    }
  };

  const handleSendChat = async (questionText?: string) => {
    if (matchId === null) return;
    const q = (questionText ?? chatInput).trim();
    if (!q) return;
    setChatInput('');
    setChatMessages((prev) => [...prev, { role: 'user', text: q }]);
    setChatLoading(true);
    try {
      const reply = await api.chatMatchAi(matchId, q, effectivePlayer || undefined);
      setChatMessages((prev) => [
        ...prev,
        { role: 'assistant', text: reply.answer_pt, rounds: reply.referenced_rounds },
      ]);
    } catch (err) {
      setChatMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: err instanceof Error ? err.message : 'Erro no chat da demo.',
        },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const activePlayerLower = (compare?.player_name || effectivePlayer || '').toLowerCase();

  const filteredMistakes = mistakes.filter((m) => {
    if (severityFilter !== 'ALL' && m.severity !== severityFilter) return false;
    if (
      onlySelectedPlayer &&
      activePlayerLower &&
      m.player_name &&
      m.player_name.toLowerCase() !== activePlayerLower
    ) {
      return false;
    }
    return true;
  });

  const visiblePoints = heatmapPoints.filter((pt) => {
    if (
      onlySelectedPlayer &&
      activePlayerLower &&
      pt.player_name &&
      pt.player_name.toLowerCase() !== activePlayerLower
    ) {
      return false;
    }
    if (budgetFilter !== 'ALL' && (pt.budget_tier ?? '').toUpperCase() !== budgetFilter) {
      return false;
    }
    if (timeFilter !== 'ALL') {
      const rt = pt.round_t_sec;
      if (rt == null) return false;
      if (timeFilter === 'EARLY_20S' && rt > 20) return false;
      if (timeFilter === 'MID_ROUND' && (rt <= 20 || rt > 60)) return false;
      if (timeFilter === 'LATE_ROUND' && rt <= 60) return false;
    }
    if (pt.event_type === 'KILL') return showKills;
    if (pt.event_type === 'DEATH') return showDeaths;
    return showUtility;
  });

  if (matches.length === 0 && matchId === null) {
    return (
      <div className="max-w-4xl mx-auto p-6">
        <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-8 text-center space-y-2">
          <h2 className="text-base font-bold text-white">Nenhuma Demo Analisada</h2>
          <p className="text-xs text-slate-400">
            Importa uma demo em &quot;Minhas Demos&quot; para veres o heatmap, os erros por ronda e o Coach IA.
          </p>
        </div>
      </div>
    );
  }

  const visibleMatches = matches.filter((m) => (m.demo_type ?? 'mine') === demoFilter);

  const handleSwitchDemoFilter = (nextFilter: 'mine' | 'pro') => {
    setDemoFilter(nextFilter);
    const list = matches.filter((m) => (m.demo_type ?? 'mine') === nextFilter);
    if (list.length > 0) {
      onSelectMatch(list[0].id);
    }
  };

  return (
    <div className="max-w-[1920px] mx-auto p-4 space-y-4">
      {/* Match Selector & Header */}
      <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex rounded-lg bg-[#090d16] border border-slate-700 p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => handleSwitchDemoFilter('mine')}
              className={`px-2.5 py-1 rounded-md font-bold transition ${
                demoFilter === 'mine'
                  ? 'bg-sky-600 text-white'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              Minhas
            </button>
            <button
              type="button"
              onClick={() => handleSwitchDemoFilter('pro')}
              className={`px-2.5 py-1 rounded-md font-bold transition ${
                demoFilter === 'pro'
                  ? 'bg-amber-500 text-slate-950'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              Pros
            </button>
          </div>
          <label className="text-xs font-semibold text-slate-400">Partida:</label>
          <select
            value={visibleMatches.some((m) => m.id === matchId) ? (matchId ?? '') : ''}
            onChange={(e) => onSelectMatch(Number(e.target.value))}
            className="bg-[#090d16] border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white font-semibold"
          >
            {visibleMatches.length === 0 ? (
              <option value="">Sem demos nesta categoria</option>
            ) : (
              visibleMatches.map((m) => (
                <option key={m.id} value={m.id}>
                  #{m.id} — {m.map_slug.toUpperCase()} ({m.score_us}-{m.score_them} {m.result})
                </option>
              ))
            )}
          </select>
          {compare && (
            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-slate-400">Jogador:</label>
              {compare.scoreboard && compare.scoreboard.length > 0 ? (
                <select
                  value={compare.player_name}
                  onChange={(e) => setMatchPlayerOverride(e.target.value)}
                  className="bg-[#090d16] border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-sky-300 font-bold"
                >
                  {compare.scoreboard.map((row) => (
                    <option key={row.player_name} value={row.player_name}>
                      {row.player_name} ({row.kills}/{row.deaths})
                    </option>
                  ))}
                </select>
              ) : (
                <strong className="text-xs text-sky-300">{compare.player_name}</strong>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          disabled={analyzing || matchId === null}
          onClick={handleRunAnalysis}
          className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-bold text-white transition"
        >
          {analyzing ? 'A analisar com Coach IA...' : '✨ Gerar Análise Coach IA'}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs font-mono">
          {error}
        </div>
      )}

      {loading && (
        <div className="text-xs text-slate-400 font-mono p-4">A carregar dados da partida...</div>
      )}

      {compare && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          {/* Left Column: Radar Heatmap + Gap Score Pillars */}
          <div className="xl:col-span-5 space-y-4">
            {/* Heatmap */}
            <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-white">
                  Heatmap Real — {compare.map_slug.toUpperCase()}
                </h3>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setOnlySelectedPlayer((v) => !v)}
                    className={`px-2 py-0.5 rounded border font-semibold ${
                      onlySelectedPlayer
                        ? 'bg-amber-500/20 border-amber-500/50 text-amber-300'
                        : 'bg-slate-900 border-slate-700 text-slate-400'
                    }`}
                  >
                    {onlySelectedPlayer ? `Só ${compare.player_name}` : 'Todos'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowKills((v) => !v)}
                    className={`px-2 py-0.5 rounded border ${
                      showKills
                        ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-300'
                        : 'bg-slate-900 border-slate-700 text-slate-500'
                    }`}
                  >
                    Kills
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowDeaths((v) => !v)}
                    className={`px-2 py-0.5 rounded border ${
                      showDeaths
                        ? 'bg-rose-500/20 border-rose-500/50 text-rose-300'
                        : 'bg-slate-900 border-slate-700 text-slate-500'
                    }`}
                  >
                    Mortes
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowUtility((v) => !v)}
                    className={`px-2 py-0.5 rounded border ${
                      showUtility
                        ? 'bg-sky-500/20 border-sky-500/50 text-sky-300'
                        : 'bg-slate-900 border-slate-700 text-slate-500'
                    }`}
                  >
                    Utilitários
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowCallouts((v) => !v)}
                    className={`px-2 py-0.5 rounded border ${
                      showCallouts
                        ? 'bg-slate-700/60 border-slate-500 text-slate-200'
                        : 'bg-slate-900 border-slate-700 text-slate-500'
                    }`}
                  >
                    Callouts
                  </button>
                </div>
              </div>

              {/* Cross-filters: Economy & Round Time Window */}
              <div className="flex flex-wrap items-center gap-2 text-[10px]">
                <div className="flex items-center gap-1">
                  <span className="text-slate-500 font-semibold">Eco:</span>
                  {(['ALL', 'FULL_BUY', 'HALF_BUY', 'FORCE_BUY', 'ECO'] as const).map((tier) => (
                    <button
                      key={tier}
                      type="button"
                      onClick={() => setBudgetFilter(tier)}
                      className={`px-1.5 py-0.5 rounded border transition ${
                        budgetFilter === tier
                          ? 'bg-sky-500/20 border-sky-500/50 text-sky-300 font-bold'
                          : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {tier === 'ALL'
                        ? 'Todas'
                        : tier === 'FULL_BUY'
                          ? 'Full'
                          : tier === 'HALF_BUY'
                            ? 'Half'
                            : tier === 'FORCE_BUY'
                              ? 'Force'
                              : 'Eco'}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-1">
                  <span className="text-slate-500 font-semibold">Tempo:</span>
                  {(
                    [
                      ['ALL', 'Toda'],
                      ['EARLY_20S', '0–20s'],
                      ['MID_ROUND', '20–60s'],
                      ['LATE_ROUND', '60s+'],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setTimeFilter(key)}
                      className={`px-1.5 py-0.5 rounded border transition ${
                        timeFilter === key
                          ? 'bg-amber-500/20 border-amber-500/50 text-amber-300 font-bold'
                          : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="relative aspect-square w-full rounded-lg overflow-hidden bg-[#07090e] border border-slate-800">
                <img
                  src={`/radars/${compare.map_slug}.png`}
                  alt={`Radar ${compare.map_slug}`}
                  className="w-full h-full object-contain opacity-85"
                />
                {showCallouts &&
                  mapCallouts.map((c) => (
                    <span
                      key={c.id}
                      className="absolute -translate-x-1/2 -translate-y-1/2 px-1 rounded bg-black/55 text-[8px] font-semibold text-slate-200/85 pointer-events-none whitespace-nowrap select-none"
                      style={{ left: `${c.radar_x}%`, top: `${c.radar_y}%` }}
                    >
                      {c.name_en}
                    </span>
                  ))}
                {!duelFocus &&
                  visiblePoints.map((pt) => {
                    const color =
                      pt.event_type === 'KILL'
                        ? 'bg-emerald-400 border-emerald-950'
                        : pt.event_type === 'DEATH'
                          ? 'bg-rose-500 border-rose-950'
                          : pt.event_type === 'SMOKE'
                            ? 'bg-slate-200 border-slate-900'
                            : pt.event_type === 'MOLOTOV'
                              ? 'bg-orange-400 border-orange-950'
                              : pt.event_type === 'FLASH'
                                ? 'bg-yellow-300 border-yellow-950'
                                : 'bg-purple-400 border-purple-950';
                    const isClickable = pt.event_type === 'KILL' || pt.event_type === 'DEATH';
                    return (
                      <div
                        key={pt.id}
                        onClick={isClickable ? () => handleOpenDuelFocus(pt.id) : undefined}
                        title={`R${pt.round_num} ${pt.event_type} • ${pt.callout || 'Mapa'} • ${pt.weapon || pt.player_name}${isClickable ? ' (Clica para ver caminho)' : ''}`}
                        className={`absolute w-2.5 h-2.5 -ml-1.25 -mt-1.25 rounded-full border ${color} opacity-85 hover:scale-150 transition ${isClickable ? 'cursor-pointer' : ''}`}
                        style={{ left: `${pt.radar_x}%`, top: `${pt.radar_y}%` }}
                      />
                    );
                  })}

                {duelFocus && (
                  <svg viewBox="0 0 100 100" className="absolute inset-0 w-full h-full pointer-events-none">
                    {duelFocus.opponent_point && (
                      <line
                        x1={duelFocus.you_point.x}
                        y1={duelFocus.you_point.y}
                        x2={duelFocus.opponent_point.x}
                        y2={duelFocus.opponent_point.y}
                        stroke="#cbd5e1"
                        strokeWidth="0.6"
                        strokeDasharray="1.5 1"
                        strokeOpacity="0.8"
                      />
                    )}
                    {/* YOU */}
                    {duelFocus.you_point.yaw != null && (
                      <path
                        d={fovConePath(duelFocus.you_point.x, duelFocus.you_point.y, duelFocus.you_point.yaw)}
                        fill="#34d399"
                        fillOpacity="0.22"
                        stroke="#34d399"
                        strokeWidth="0.3"
                        strokeOpacity="0.55"
                      />
                    )}
                    <circle
                      cx={duelFocus.you_point.x}
                      cy={duelFocus.you_point.y}
                      r="2.2"
                      fill="#34d399"
                      stroke="#ffffff"
                      strokeWidth="0.5"
                    />
                    <text
                      x={duelFocus.you_point.x}
                      y={Math.max(4, duelFocus.you_point.y - 3)}
                      textAnchor="middle"
                      fontSize="2.3"
                      fill="#6ee7b7"
                      fontWeight="bold"
                    >
                      Tu ({duelFocus.you_point.callout})
                    </text>

                    {/* OPPONENT (who you killed or who killed you) */}
                    {duelFocus.opponent_point && (
                      <>
                        {duelFocus.opponent_point.yaw != null && (
                          <path
                            d={fovConePath(
                              duelFocus.opponent_point.x,
                              duelFocus.opponent_point.y,
                              duelFocus.opponent_point.yaw
                            )}
                            fill="#f43f5e"
                            fillOpacity="0.22"
                            stroke="#f43f5e"
                            strokeWidth="0.3"
                            strokeOpacity="0.55"
                          />
                        )}
                        <circle
                          cx={duelFocus.opponent_point.x}
                          cy={duelFocus.opponent_point.y}
                          r="2.2"
                          fill="#f43f5e"
                          stroke="#ffffff"
                          strokeWidth="0.5"
                        />
                        <text
                          x={duelFocus.opponent_point.x}
                          y={Math.max(4, duelFocus.opponent_point.y - 3)}
                          textAnchor="middle"
                          fontSize="2.3"
                          fill="#fda4af"
                          fontWeight="bold"
                        >
                          {duelFocus.opponent_point.player_name} ({duelFocus.opponent_point.callout})
                        </text>
                      </>
                    )}
                  </svg>
                )}
              </div>

              {/* Radar Legend */}
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-slate-400 pt-0.5">
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" /> {duelFocus ? 'Tu' : 'Kill'}</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-500 inline-block" /> {duelFocus ? 'Quem mataste / te matou' : 'Morte'}</span>
                {!duelFocus && (
                  <>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-slate-200 inline-block" /> Smoke</span>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-orange-400 inline-block" /> Molotov</span>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-yellow-300 inline-block" /> Flash</span>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-purple-400 inline-block" /> HE</span>
                  </>
                )}
              </div>

              {duelFocus ? (
                <div className="rounded-lg bg-[#090d16] border border-sky-500/40 p-3 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-white">
                        Ronda {duelFocus.round_num} • {duelFocus.event.event_type}
                      </span>
                      {duelFocus.duel_angle_label_pt && (
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            duelFocus.duel_angle_classification === 'BACKSTAB'
                              ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                              : duelFocus.duel_angle_classification === 'OFF_ANGLE'
                                ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                                : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                          }`}
                        >
                          {duelFocus.duel_angle_label_pt}
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => setDuelFocus(null)}
                      className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-bold"
                    >
                      × Voltar ao Heatmap Completo
                    </button>
                  </div>
                  <p className="text-slate-200 leading-snug">{duelFocus.verdict_pt}</p>
                </div>
              ) : (
                <p className="text-[11px] text-slate-500">
                  {duelLoading
                    ? 'A localizar adversário...'
                    : `${visiblePoints.length} eventos X/Y visíveis no radar — clica numa Kill ou Morte para ver onde estava o adversário.`}
                </p>
              )}
            </div>

            {/* 5 Pillars Gap Score */}
            <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-white">Gap Score vs. Pros</h3>
                <span className="text-xl font-black font-mono text-sky-400">
                  {compare.overall_gap_score}/100
                </span>
              </div>
              <div className="space-y-2.5">
                {compare.pillars.map((pil) => (
                  <div key={pil.pillar} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-300 font-medium">{pil.pillar}</span>
                      <span className="font-mono text-slate-200">{pil.score}/100</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          pil.score >= 70
                            ? 'bg-emerald-500'
                            : pil.score >= 50
                              ? 'bg-amber-400'
                              : 'bg-rose-500'
                        }`}
                        style={{ width: `${pil.score}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Right Column: Stats & Aim Panel + AI Coach + Mistakes + Interactive Chat */}
          <div className="xl:col-span-7 space-y-4">
            {/* Personal Final Stats & Aim/Spray Cards */}
            <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-white">
                  Estatísticas Finais &amp; Pontaria — {compare.player_name}
                </h3>
                <span className="text-xs font-mono text-slate-400">
                  {compare.score} ({compare.result})
                </span>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                {[
                  {
                    label: 'K / D / A',
                    value: `${compare.player_metrics.kills}/${compare.player_metrics.deaths}/${compare.player_metrics.assists}`,
                    sub: `K/D ${compare.player_metrics.kd} (Pro ${compare.pro_metrics.avg_kd})`,
                    accent: 'text-white',
                  },
                  {
                    label: 'ADR',
                    value: String(compare.player_metrics.adr),
                    sub: `Pro: ${compare.pro_metrics.avg_adr}`,
                    accent: 'text-sky-300',
                  },
                  {
                    label: 'Headshot %',
                    value: `${compare.player_metrics.hs_pct}%`,
                    sub: `${compare.player_metrics.headshots ?? 0} HS (Pro ${compare.pro_metrics.avg_hs_pct}%)`,
                    accent: 'text-purple-300',
                  },
                  {
                    label: 'Openings / Util',
                    value: `${compare.player_metrics.opening_kills ?? 0}K / ${compare.player_metrics.opening_deaths ?? 0}D`,
                    sub: `${compare.player_metrics.utility_thrown ?? 0} nades (${compare.player_metrics.util_per_round}/r)`,
                    accent: 'text-amber-300',
                  },
                  {
                    label: 'Accuracy %',
                    value: `${compare.player_metrics.accuracy_pct ?? 0}%`,
                    sub: `${compare.player_metrics.shots_hit ?? 0} / ${compare.player_metrics.shots_fired ?? 0} tiros`,
                    accent: 'text-emerald-300',
                  },
                  {
                    label: 'Missed Shots',
                    value: String(compare.player_metrics.missed_shots ?? 0),
                    sub: 'Tiros falhados (armas)',
                    accent: 'text-rose-300',
                  },
                  {
                    label: 'Spray Accuracy',
                    value: `${compare.player_metrics.spray_accuracy_pct ?? 0}%`,
                    sub: `${compare.player_metrics.spray_shots ?? 0} tiros em rajada`,
                    accent: 'text-cyan-300',
                  },
                  {
                    label: 'Flash Assists',
                    value: String(compare.player_metrics.flash_assists),
                    sub: `Pro: ${compare.pro_metrics.avg_flash_assists}`,
                    accent: 'text-yellow-300',
                  },
                  {
                    label: 'Time-to-Damage',
                    value: compare.player_metrics.avg_ttd_ms ? `${compare.player_metrics.avg_ttd_ms} ms` : '—',
                    sub: `Pro: ${compare.pro_metrics.avg_ttd_ms ?? 265} ms`,
                    accent: 'text-indigo-300',
                  },
                  {
                    label: 'Crosshair Error',
                    value: compare.player_metrics.avg_crosshair_error_deg ? `${compare.player_metrics.avg_crosshair_error_deg}°` : '—',
                    sub: `Pro: ${compare.pro_metrics.avg_crosshair_error_deg ?? 6.5}°`,
                    accent: 'text-fuchsia-300',
                  },
                  {
                    label: 'Counter-Strafe',
                    value: compare.player_metrics.counter_strafe_pct ? `${compare.player_metrics.counter_strafe_pct}%` : '—',
                    sub: `Em movimento: ${compare.player_metrics.moving_shots_pct ?? 0}% (Pro ${compare.pro_metrics.avg_counter_strafe_pct ?? 86}%)`,
                    accent: 'text-teal-300',
                  },
                  {
                    label: 'Spacing Equipa',
                    value: compare.player_metrics.avg_teammate_spacing_units ? `${Math.round(compare.player_metrics.avg_teammate_spacing_units)}u` : '—',
                    sub: `${compare.player_metrics.isolated_peeks_count ?? 0} peeks isolados`,
                    accent: 'text-orange-300',
                  },
                ].map((stat) => (
                  <div
                    key={stat.label}
                    className="rounded-lg bg-[#090d16] border border-slate-800 p-2.5"
                  >
                    <p className="text-[10px] uppercase text-slate-400">{stat.label}</p>
                    <p className={`text-base font-black font-mono mt-0.5 ${stat.accent}`}>
                      {stat.value}
                    </p>
                    <p className="text-[10px] text-slate-500 mt-0.5">{stat.sub}</p>
                  </div>
                ))}
              </div>

              {compare.scoreboard && compare.scoreboard.length > 0 && (
                <details className="pt-1">
                  <summary className="cursor-pointer text-xs font-semibold text-sky-400 hover:text-sky-300 select-none">
                    Ver Scoreboard Completo ({compare.scoreboard.length} jogadores)
                  </summary>
                  <div className="overflow-x-auto mt-2">
                    <table className="w-full text-[11px] text-left font-mono">
                      <thead className="text-[10px] uppercase text-slate-400 border-b border-slate-800">
                        <tr>
                          <th className="py-1.5 pr-2">Jogador</th>
                          <th className="py-1.5 px-1.5">K/D/A</th>
                          <th className="py-1.5 px-1.5">ADR</th>
                          <th className="py-1.5 px-1.5">HS%</th>
                          <th className="py-1.5 px-1.5">Acc%</th>
                          <th className="py-1.5 px-1.5">Missed</th>
                          <th className="py-1.5 px-1.5">Spray%</th>
                          <th className="py-1.5 px-1.5">Util</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {compare.scoreboard.map((row) => {
                          const isMe =
                            row.player_name.toLowerCase() === compare.player_name.toLowerCase();
                          return (
                            <tr
                              key={row.player_name}
                              className={isMe ? 'bg-sky-500/10 text-white font-bold' : 'text-slate-300'}
                            >
                              <td className="py-1.5 pr-2 truncate max-w-[130px]">
                                {row.player_name}
                              </td>
                              <td className="py-1.5 px-1.5">
                                {row.kills}/{row.deaths}/{row.assists}
                              </td>
                              <td className="py-1.5 px-1.5">{row.adr}</td>
                              <td className="py-1.5 px-1.5">{row.hs_pct}%</td>
                              <td className="py-1.5 px-1.5">{row.accuracy_pct}%</td>
                              <td className="py-1.5 px-1.5 text-rose-300">{row.missed_shots}</td>
                              <td className="py-1.5 px-1.5 text-cyan-300">{row.spray_accuracy_pct}%</td>
                              <td className="py-1.5 px-1.5">{row.utility_thrown}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
            </div>

            {/* AI Coach Analysis Panel */}
            {analysis && (
              <div className="rounded-xl bg-[#0e131e] border border-emerald-500/30 p-4 space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-emerald-300">
                    Relatório Coach IA ({analysis.source})
                  </h3>
                </div>
                <p className="text-xs text-slate-200 leading-relaxed">{analysis.summary_pt}</p>

                {analysis.categories && analysis.categories.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5 text-[11px]">
                    {analysis.categories.map((cat) => {
                      const badgeCls =
                        cat.status === 'BOM'
                          ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30'
                          : cat.status === 'MELHORAR'
                            ? 'bg-amber-500/20 text-amber-300 border-amber-500/30'
                            : 'bg-rose-500/20 text-rose-300 border-rose-500/30';
                      return (
                        <div
                          key={cat.name}
                          className="rounded-lg bg-[#090d16] border border-slate-800 p-2.5 space-y-1"
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-bold text-slate-100 truncate">{cat.name}</span>
                            <span className={`px-1.5 py-0.5 rounded border text-[9px] font-bold ${badgeCls}`}>
                              {cat.status}
                            </span>
                          </div>
                          <p className="text-slate-300 leading-snug">{cat.summary_pt}</p>
                          <p className="text-sky-300/90 leading-snug">→ {cat.tip_pt}</p>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/20 p-3 space-y-1.5">
                    <p className="font-bold text-emerald-300">O que fizeste bem</p>
                    <ul className="list-disc pl-4 space-y-1 text-slate-200">
                      {analysis.what_you_did_well.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="rounded-lg bg-amber-500/10 border border-amber-500/20 p-3 space-y-1.5">
                    <p className="font-bold text-amber-300">O que os Pros fazem diferente</p>
                    <ul className="space-y-1.5 text-slate-200">
                      {analysis.pro_comparison_insights.map((item, idx) => (
                        <li key={idx} className="flex items-start justify-between gap-2">
                          <span>• {item}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setSimTarget({
                                roundNum: 1,
                                callout: '',
                                improvementText: item,
                              })
                            }
                            className="px-2 py-0.5 rounded bg-amber-500/20 hover:bg-amber-500/40 text-amber-200 text-[10px] font-bold shrink-0 transition"
                          >
                            ▶ Simular 2D
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                {analysis.top_critical_mistakes.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-bold text-rose-300">Top Erros Críticos</p>
                    <div className="space-y-1.5">
                      {analysis.top_critical_mistakes.map((m, idx) => (
                        <div
                          key={idx}
                          className="rounded-lg bg-[#090d16] border border-slate-800 hover:border-sky-500/40 p-2.5 text-xs flex items-start justify-between gap-3 transition"
                        >
                          <div className="space-y-0.5">
                            <div className="font-bold text-white">
                              Ronda {m.round} • {m.callout}
                            </div>
                            <p className="text-rose-300">{m.issue_pt}</p>
                            <p className="text-emerald-300">Correção: {m.fix_pt}</p>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setSimTarget({
                                roundNum: m.round || 1,
                                callout: m.callout || '',
                                improvementText: `${m.issue_pt} → ${m.fix_pt}`,
                              })
                            }
                            className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-bold shrink-0 transition"
                          >
                            ▶ Simular 2D
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {analysis.training_plan.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-bold text-sky-300">Plano de Treino Recomendado</p>
                      {analysis.match_id && (
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                const cfg = await api.getMatchPracticeCfg(analysis.match_id);
                                await navigator.clipboard.writeText(cfg.console_one_liner);
                              } catch {
                                // ignore clipboard failure
                              }
                            }}
                            className="px-2 py-0.5 rounded bg-sky-500/20 hover:bg-sky-500/35 text-sky-200 border border-sky-500/30 text-[10px] font-bold transition"
                          >
                            Copiar Comandos Consola
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                const cfg = await api.getMatchPracticeCfg(analysis.match_id);
                                const blob = new Blob([cfg.cfg_text], { type: 'text/plain;charset=utf-8' });
                                const url = URL.createObjectURL(blob);
                                const a = document.createElement('a');
                                a.href = url;
                                a.download = cfg.filename;
                                a.click();
                                URL.revokeObjectURL(url);
                              } catch {
                                // ignore download failure
                              }
                            }}
                            className="px-2 py-0.5 rounded bg-emerald-500/20 hover:bg-emerald-500/35 text-emerald-200 border border-emerald-500/30 text-[10px] font-bold transition"
                          >
                            Descarregar .cfg
                          </button>
                        </div>
                      )}
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                      {analysis.training_plan.map((t, idx) => (
                        <div
                          key={idx}
                          className="rounded-lg bg-[#090d16] border border-slate-800 p-2.5 text-xs"
                        >
                          <div className="font-bold text-sky-300">
                            {t.focus} ({t.duration_min}m)
                          </div>
                          <p className="text-slate-300 mt-1">{t.drill}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Feedback & Prompt Tuning Bar */}
                <div className="rounded-lg bg-[#090d16] border border-slate-800 p-3 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-slate-200">Avaliar Review &amp; Treinar Coach</span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleSubmitReviewFeedback(1)}
                        className="px-2.5 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/40 text-emerald-300 border border-emerald-500/30 font-bold text-[11px]"
                      >
                        👍 Útil
                      </button>
                      <button
                        type="button"
                        onClick={() => handleSubmitReviewFeedback(-1)}
                        className="px-2.5 py-1 rounded bg-rose-600/20 hover:bg-rose-600/40 text-rose-300 border border-rose-500/30 font-bold text-[11px]"
                      >
                        👎 Corrigir
                      </button>
                      <a
                        href={`/api/coaching/feedback/export${effectivePlayer ? `?player_name=${encodeURIComponent(effectivePlayer)}` : ''}`}
                        className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[10px] font-semibold"
                      >
                        Exportar .jsonl
                      </a>
                    </div>
                  </div>
                  <input
                    type="text"
                    value={fbComment}
                    onChange={(e) => setFbComment(e.target.value)}
                    placeholder="Regra curta opcional (ex.: 'Não sugerir smoke em ECO' ou 'Focar em trades no Mid')..."
                    className="w-full rounded bg-[#0e131e] border border-slate-700 px-2.5 py-1.5 text-[11px] text-slate-200 placeholder:text-slate-500"
                  />
                  {fbStatus && <p className="text-[11px] text-sky-300">{fbStatus}</p>}
                  {learnedRules.length > 0 && (
                    <details className="pt-1">
                      <summary className="cursor-pointer text-[11px] text-slate-400 hover:text-slate-200">
                        Regras Aprendidas ({learnedRules.length})
                      </summary>
                      <div className="mt-1.5 space-y-1">
                        {learnedRules.slice(0, 8).map((r) => (
                          <div key={r.id} className="flex items-center justify-between gap-2 text-[11px] bg-[#0e131e] px-2 py-1 rounded border border-slate-800">
                            <span className={r.rating > 0 ? 'text-emerald-300' : 'text-rose-300'}>
                              {r.rating > 0 ? '👍' : '👎'} [{r.map_slug || 'geral'}] {r.comment_pt}
                            </span>
                            <button
                              type="button"
                              onClick={async () => {
                                await api.deleteCoachingFeedback(r.id);
                                refreshFeedback();
                              }}
                              className="text-slate-500 hover:text-rose-400 text-[10px]"
                            >
                              Remover
                            </button>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              </div>
            )}

            {/* Round-by-Round Mistakes */}
            <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-white">
                  Erros Detetados Ronda a Ronda ({filteredMistakes.length})
                </h3>
                <div className="flex gap-1 text-[11px]">
                  {(['ALL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((sev) => (
                    <button
                      key={sev}
                      type="button"
                      onClick={() => setSeverityFilter(sev)}
                      className={`px-2 py-0.5 rounded font-semibold border ${
                        severityFilter === sev
                          ? 'bg-sky-600 text-white border-sky-500'
                          : 'bg-slate-900 text-slate-400 border-slate-700'
                      }`}
                    >
                      {sev}
                    </button>
                  ))}
                </div>
              </div>

              {filteredMistakes.length === 0 ? (
                <p className="text-xs text-slate-500 py-3">
                  Nenhum erro registado para este filtro nesta demo.
                </p>
              ) : (
                <div className="max-h-64 overflow-y-auto space-y-2 pr-1">
                  {filteredMistakes.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-lg bg-[#090d16] border border-slate-800 p-2.5 text-xs flex items-start justify-between gap-3"
                    >
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-bold text-white">R{m.round_num}</span>
                          <span className="text-slate-400">{m.side}</span>
                          {m.callout && (
                            <span className="text-sky-300 font-semibold">{m.callout}</span>
                          )}
                          <span className="text-[10px] font-mono text-slate-500">
                            {m.mistake_type}
                          </span>
                        </div>
                        <p className="text-slate-300">{m.description_pt}</p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                            m.severity === 'HIGH'
                              ? 'bg-rose-500/20 text-rose-300'
                              : m.severity === 'MEDIUM'
                                ? 'bg-amber-500/20 text-amber-300'
                                : 'bg-slate-700 text-slate-300'
                          }`}
                        >
                          {m.severity}
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            setSimTarget({
                              roundNum: m.round_num || 1,
                              callout: m.callout || '',
                              improvementText: m.description_pt,
                            })
                          }
                          className="px-2 py-0.5 rounded bg-sky-600/80 hover:bg-sky-500 text-white text-[10px] font-bold transition"
                        >
                          ▶ Simular
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Interactive Demo Chat */}
            <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
              <h3 className="text-sm font-bold text-white">Chat Interativo sobre esta Demo</h3>
              <div className="flex flex-wrap gap-1.5">
                {[
                  'Quais foram os meus maiores erros?',
                  'Como esteve o meu uso de utilitários vs Pros?',
                  'Em que zona morri mais vezes?',
                ].map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => handleSendChat(q)}
                    className="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[11px] text-slate-300 transition"
                  >
                    {q}
                  </button>
                ))}
              </div>

              {chatMessages.length > 0 && (
                <div className="max-h-56 overflow-y-auto space-y-2 rounded-lg bg-[#090d16] border border-slate-800 p-3">
                  {chatMessages.map((msg, idx) => (
                    <div
                      key={idx}
                      className={`text-xs ${
                        msg.role === 'user' ? 'text-sky-300 font-semibold' : 'text-slate-200'
                      }`}
                    >
                      <span className="uppercase text-[10px] text-slate-500 mr-1.5">
                        {msg.role === 'user' ? 'Tu:' : 'Coach IA:'}
                      </span>
                      {msg.text}
                    </div>
                  ))}
                </div>
              )}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSendChat();
                }}
                className="flex gap-2"
              >
                <input
                  type="text"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder="Pergunta algo sobre esta partida (ex: Por que perdi o round 7?)"
                  className="flex-1 bg-[#090d16] border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
                />
                <button
                  type="submit"
                  disabled={chatLoading}
                  className="px-4 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-bold text-white transition"
                >
                  {chatLoading ? '...' : 'Perguntar'}
                </button>
              </form>
            </div>
          </div>
        </div>
      )}

      {simTarget && compare && (
        <TacticalSimulatorModal
          matchId={compare.match_id}
          mapSlug={compare.map_slug}
          playerName={compare.player_name}
          roundNum={simTarget.roundNum}
          callout={simTarget.callout}
          improvementText={simTarget.improvementText}
          onClose={() => setSimTarget(null)}
        />
      )}
    </div>
  );
}
