import { useEffect, useState } from 'react';
import { api } from '../api';
import { TacticalSimulatorModal } from './TacticalSimulatorModal';
import type {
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
  const [duelWindowSec, setDuelWindowSec] = useState<5 | 8 | 10>(8);
  const [duelLoading, setDuelLoading] = useState(false);
  const [duelTime, setDuelTime] = useState(0);
  const [duelPlaying, setDuelPlaying] = useState(true);

  const duelMinT = duelFocus?.t_start ?? Math.min(...(duelFocus?.tracks.flatMap((t) => t.points.map((p) => p.t_sec)) ?? [0]));
  const duelMaxT = duelFocus?.t_end ?? Math.max(...(duelFocus?.tracks.flatMap((t) => t.points.map((p) => p.t_sec)) ?? [1]));

  useEffect(() => {
    if (!duelFocus || !duelPlaying) return;
    let rafId: number;
    let lastTs: number | null = null;
    const step = (ts: number) => {
      if (lastTs !== null) {
        const dt = (ts - lastTs) / 1000;
        setDuelTime((prev) => {
          const next = prev + dt;
          if (next >= duelMaxT) {
            setDuelPlaying(false);
            return duelMaxT;
          }
          return next;
        });
      }
      lastTs = ts;
      rafId = requestAnimationFrame(step);
    };
    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [duelFocus, duelPlaying, duelMaxT]);

  const handleOpenDuelFocus = async (eventId: number, winSec: 5 | 8 | 10 = duelWindowSec) => {
    if (matchId === null) return;
    setDuelLoading(true);
    try {
      const res = await api.getMatchDuelFocus(matchId, eventId, winSec);
      setDuelFocus(res);
      const startT = res.t_start ?? Math.min(...res.tracks.flatMap((t) => t.points.map((p) => p.t_sec)), 0);
      setDuelTime(startT);
      setDuelPlaying(true);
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
                </div>
              </div>

              <div className="relative aspect-square w-full rounded-lg overflow-hidden bg-[#07090e] border border-slate-800">
                <img
                  src={`/radars/${compare.map_slug}.png`}
                  alt={`Radar ${compare.map_slug}`}
                  className="w-full h-full object-contain opacity-85"
                />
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
                    <defs>
                      <marker id="duelArrowYou" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="3.5" markerHeight="3.5" orient="auto-start-reverse">
                        <path d="M 0 1 L 8 5 L 0 9 z" fill="#34d399" />
                      </marker>
                      <marker id="duelArrowEnemy" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="3.5" markerHeight="3.5" orient="auto-start-reverse">
                        <path d="M 0 1 L 8 5 L 0 9 z" fill="#f43f5e" />
                      </marker>
                      <marker id="duelArrowMate" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="3.5" markerHeight="3.5" orient="auto-start-reverse">
                        <path d="M 0 1 L 8 5 L 0 9 z" fill="#38bdf8" />
                      </marker>
                    </defs>
                    {duelFocus.tracks.map((tr, idx) => {
                      if (tr.points.length === 0) return null;
                      const stroke =
                        tr.role === 'YOU'
                          ? '#34d399'
                          : tr.role === 'TEAMMATE'
                            ? '#38bdf8'
                            : idx % 2 === 1
                              ? '#f43f5e'
                              : '#fb923c';
                      const marker =
                        tr.role === 'YOU'
                          ? 'url(#duelArrowYou)'
                          : tr.role === 'TEAMMATE'
                            ? 'url(#duelArrowMate)'
                            : 'url(#duelArrowEnemy)';
                      const poly = tr.points.map((p) => `${p.x},${p.y}`).join(' ');
                      // Interpolate animated position at duelTime
                      let curX = tr.points[0].x;
                      let curY = tr.points[0].y;
                      if (duelTime >= tr.points[tr.points.length - 1].t_sec) {
                        curX = tr.points[tr.points.length - 1].x;
                        curY = tr.points[tr.points.length - 1].y;
                      } else {
                        for (let i = 0; i < tr.points.length - 1; i++) {
                          const a = tr.points[i];
                          const b = tr.points[i + 1];
                          if (duelTime >= a.t_sec && duelTime <= b.t_sec) {
                            const alpha = (duelTime - a.t_sec) / Math.max(0.01, b.t_sec - a.t_sec);
                            curX = a.x + (b.x - a.x) * alpha;
                            curY = a.y + (b.y - a.y) * alpha;
                            break;
                          }
                        }
                      }
                      const diedNow = duelFocus.window_events.some(
                        (ev) =>
                          ev.event_type === 'DEATH' &&
                          ev.player_name.toLowerCase() === tr.player_name.toLowerCase() &&
                          duelTime >= (ev.t_sec ?? duelFocus.t_event)
                      );
                      return (
                        <g key={`${tr.player_name}-${idx}`}>
                          {tr.points.length >= 2 && (
                            <polyline
                              fill="none"
                              stroke={stroke}
                              strokeWidth="0.65"
                              strokeDasharray="1.2 0.9"
                              strokeOpacity="0.45"
                              points={poly}
                              markerEnd={marker}
                            />
                          )}
                          {diedNow ? (
                            <g opacity="0.8">
                              <line x1={curX - 1.5} y1={curY - 1.5} x2={curX + 1.5} y2={curY + 1.5} stroke="#f43f5e" strokeWidth="0.7" />
                              <line x1={curX + 1.5} y1={curY - 1.5} x2={curX - 1.5} y2={curY + 1.5} stroke="#f43f5e" strokeWidth="0.7" />
                            </g>
                          ) : (
                            <circle cx={curX} cy={curY} r="2.1" fill={stroke} stroke="#ffffff" strokeWidth="0.45" />
                          )}
                          <text x={curX} y={Math.max(4, curY - 2.8)} textAnchor="middle" fontSize="2.3" fill="#f8fafc" fontWeight="bold">
                            {tr.role === 'YOU' ? 'Tu' : tr.player_name}
                          </text>
                        </g>
                      );
                    })}
                    {duelFocus.window_events.map((ev) => {
                      const evT = ev.t_sec ?? duelFocus.t_event;
                      if (duelTime < evT) return null;
                      const isRecent = duelTime <= evT + 1.0;
                      if (ev.event_type === 'SMOKE') {
                        if (duelTime > evT + 14.0) return null;
                        return (
                          <g key={`wev-${ev.id}`}>
                            <circle cx={ev.radar_x} cy={ev.radar_y} r="3.2" fill="#94a3b8" fillOpacity="0.55" stroke="#f8fafc" strokeWidth="0.35" strokeDasharray="0.8 0.5" />
                            <text x={ev.radar_x} y={ev.radar_y + 0.5} textAnchor="middle" fontSize="1.5" fill="#fff" fontWeight="bold">SMOKE</text>
                          </g>
                        );
                      }
                      if (ev.event_type === 'MOLOTOV') {
                        if (duelTime > evT + 7.0) return null;
                        return (
                          <g key={`wev-${ev.id}`}>
                            <circle cx={ev.radar_x} cy={ev.radar_y} r="2.6" fill="#f97316" fillOpacity="0.5" stroke="#fb923c" strokeWidth="0.35" />
                            <text x={ev.radar_x} y={ev.radar_y + 0.5} textAnchor="middle" fontSize="1.4" fill="#ffedd5" fontWeight="bold">MOLO</text>
                          </g>
                        );
                      }
                      if (ev.event_type === 'FLASH' || ev.event_type === 'HE') {
                        if (duelTime > evT + 1.8) return null;
                        const col = ev.event_type === 'FLASH' ? '#fde047' : '#c084fc';
                        return (
                          <g key={`wev-${ev.id}`}>
                            <circle cx={ev.radar_x} cy={ev.radar_y} r={isRecent ? '3.0' : '1.8'} fill={col} fillOpacity="0.35" stroke={col} strokeWidth="0.45" />
                            <text x={ev.radar_x} y={ev.radar_y + 0.45} textAnchor="middle" fontSize="1.4" fill="#fff" fontWeight="bold">{ev.event_type}</text>
                          </g>
                        );
                      }
                      return (
                        <g key={`wev-${ev.id}`}>
                          {isRecent && (
                            <circle
                              cx={ev.radar_x}
                              cy={ev.radar_y}
                              r="3.6"
                              fill="none"
                              stroke={ev.event_type === 'KILL' ? '#34d399' : '#f43f5e'}
                              strokeWidth="0.55"
                              strokeOpacity="0.85"
                            />
                          )}
                          <circle
                            cx={ev.radar_x}
                            cy={ev.radar_y}
                            r="1.3"
                            fill={ev.event_type === 'KILL' ? '#10b981' : '#f43f5e'}
                            stroke="#ffffff"
                            strokeWidth="0.4"
                          />
                          {isRecent && (
                            <text
                              x={ev.radar_x}
                              y={Math.max(4, ev.radar_y - 4.0)}
                              textAnchor="middle"
                              fontSize="1.6"
                              fill={ev.event_type === 'KILL' ? '#6ee7b7' : '#fda4af'}
                              fontWeight="bold"
                            >
                              {ev.event_type === 'KILL' ? 'KILL' : 'MORTE'}
                            </text>
                          )}
                        </g>
                      );
                    })}
                  </svg>
                )}
              </div>

              {/* Radar Legend */}
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-slate-400 pt-0.5">
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" /> {duelFocus ? 'Tu / Kill' : 'Kill'}</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-500 inline-block" /> {duelFocus ? 'Inimigo / Morte (✕)' : 'Morte'}</span>
                {duelFocus && <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-400 inline-block" /> Colega</span>}
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-slate-200 inline-block" /> Smoke</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-orange-400 inline-block" /> Molotov</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-yellow-300 inline-block" /> Flash</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-purple-400 inline-block" /> HE</span>
              </div>

              {duelFocus ? (
                <div className="rounded-lg bg-[#090d16] border border-sky-500/40 p-3 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`px-2 py-0.5 rounded font-bold text-[10px] border ${
                          duelFocus.verdict_status === 'BOM'
                            ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                            : duelFocus.verdict_status === 'MELHORAR'
                              ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                              : 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                        }`}
                      >
                        {duelFocus.verdict_status}
                      </span>
                      <span className="font-bold text-white">
                        Ronda {duelFocus.round_num} • {duelFocus.event.callout || 'Mapa'} ({duelFocus.event.event_type})
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      {([5, 8, 10] as const).map((w) => (
                        <button
                          key={w}
                          type="button"
                          onClick={() => {
                            setDuelWindowSec(w);
                            handleOpenDuelFocus(duelFocus.event.id, w);
                          }}
                          className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                            duelWindowSec === w
                              ? 'bg-sky-600 text-white border-sky-500'
                              : 'bg-slate-900 text-slate-400 border-slate-700'
                          }`}
                        >
                          {w}s
                        </button>
                      ))}
                      <button
                        type="button"
                        onClick={() => setDuelFocus(null)}
                        className="ml-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-bold"
                      >
                        × Heatmap Completo
                      </button>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        if (!duelPlaying && duelTime >= duelMaxT - 0.05) {
                          setDuelTime(duelMinT);
                        }
                        setDuelPlaying((p) => !p);
                      }}
                      className="px-2.5 py-0.5 rounded bg-sky-600 hover:bg-sky-500 text-white text-[10px] font-bold"
                    >
                      {duelPlaying ? '⏸ Pausa' : duelTime >= duelMaxT - 0.05 ? '↻ Ver Novamente' : '▶ Play'}
                    </button>
                    <input
                      type="range"
                      min={duelMinT}
                      max={Math.max(duelMinT + 0.5, duelMaxT)}
                      step={0.1}
                      value={duelTime}
                      onChange={(e) => {
                        setDuelPlaying(false);
                        setDuelTime(Number(e.target.value));
                      }}
                      className="flex-1 accent-sky-500"
                    />
                    <span className="text-[10px] font-mono text-slate-400">
                      {Math.max(0, duelTime - duelMinT).toFixed(1)}s / {Math.max(0.5, duelMaxT - duelMinT).toFixed(1)}s
                    </span>
                  </div>
                  <p className="text-slate-200 leading-snug">{duelFocus.verdict_pt}</p>
                  <p className="text-sky-300 leading-snug">
                    <span className="font-bold">Como melhorar a trade: </span>
                    {duelFocus.trade_tip_pt}
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[10px] text-slate-400">
                    {duelFocus.tracks.map((tr, i) => (
                      <span key={i} className="px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800">
                        {tr.role === 'YOU' ? '🟢 Tu' : tr.role === 'TEAMMATE' ? `🔵 ${tr.player_name}` : `🔴 ${tr.player_name}`}
                      </span>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-[11px] text-slate-500">
                  {duelLoading
                    ? 'A carregar caminho do duelo...'
                    : `${visiblePoints.length} eventos X/Y visíveis no radar — clica numa Kill ou Morte para ver o caminho (5-10s).`}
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
