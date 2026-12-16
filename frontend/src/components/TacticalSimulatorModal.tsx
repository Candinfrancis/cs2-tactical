import { useEffect, useState } from 'react';
import { Sparkles, Video, X } from 'lucide-react';
import { api } from '../api';
import type { RoundReplayResponse, SimulationScenario } from '../types';
import { SimulatorCanvas } from './SimulatorCanvas';

interface TacticalSimulatorModalProps {
  matchId: number;
  mapSlug: string;
  playerName: string;
  roundNum: number;
  callout: string;
  improvementText: string;
  onClose: () => void;
}

export function TacticalSimulatorModal({
  matchId,
  mapSlug,
  playerName,
  roundNum,
  callout,
  improvementText,
  onClose,
}: TacticalSimulatorModalProps) {
  const [mode, setMode] = useState<'ai' | 'real'>('ai');
  const [budgetMode, setBudgetMode] = useState<'REAL' | 'ECO' | 'FORCE_BUY' | 'HALF_BUY' | 'FULL_BUY' | 'PRO'>('REAL');
  const [scenario, setScenario] = useState<SimulationScenario | null>(null);
  const [replay, setReplay] = useState<RoundReplayResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [simFbNote, setSimFbNote] = useState('');
  const [simFbMsg, setSimFbMsg] = useState<string | null>(null);
  const [copiedUtilIdx, setCopiedUtilIdx] = useState<number | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [seekRequest, setSeekRequest] = useState<{ time: number; seq: number } | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);

    const budgetOverride =
      budgetMode === 'REAL' ? undefined : budgetMode === 'PRO' ? 'FULL_BUY' : budgetMode;
    const weaponOverride = budgetMode === 'PRO' ? 'AK-47' : undefined;

    Promise.all([
      api.simulateMatchImprovement(matchId, {
        round_num: roundNum,
        callout,
        improvement_text: improvementText,
        player_name: playerName || undefined,
        budget_override: budgetOverride,
        weapon_override: weaponOverride,
        force_refresh: refreshTick > 0,
      }),
      api.getRoundReplay(matchId, roundNum).catch(() => null),
    ])
      .then(([simRes, repRes]) => {
        if (!active) return;
        setScenario(simRes);
        setReplay(repRes);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Erro ao gerar simulação tática');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [matchId, roundNum, callout, improvementText, playerName, budgetMode, refreshTick]);

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-5xl rounded-2xl bg-[#0b0f19] border border-slate-700 shadow-2xl overflow-hidden flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="px-4 py-3 bg-[#101624] border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-bold uppercase">
                Simulador 2D • R{roundNum}
              </span>
              <h3 className="text-sm font-bold text-white">
                {scenario?.title_pt || `Simulação Tática — ${mapSlug.toUpperCase()}`}
              </h3>
            </div>
            <p className="text-[11px] text-slate-400 mt-0.5 line-clamp-1">{improvementText}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Budget / Weapon Selector */}
            {mode === 'ai' && (
              <div className="inline-flex items-center rounded-lg bg-[#070a11] border border-slate-700 p-0.5 text-[10px]">
                {(
                  [
                    { id: 'REAL', label: 'Real' },
                    { id: 'ECO', label: 'ECO' },
                    { id: 'FORCE_BUY', label: 'Force' },
                    { id: 'HALF_BUY', label: 'Half' },
                    { id: 'FULL_BUY', label: 'Full Buy' },
                    { id: 'PRO', label: 'Pro Ideal' },
                  ] as const
                ).map((b) => (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => {
                      setBudgetMode(b.id);
                      setSeekRequest({ time: 0, seq: Date.now() });
                    }}
                    className={`px-2 py-1 rounded font-bold transition ${
                      budgetMode === b.id
                        ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                        : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    {b.label}
                  </button>
                ))}
              </div>
            )}

            {/* Mode Switch: AI Simulation vs Real Replay */}
            <div className="inline-flex rounded-lg bg-[#070a11] border border-slate-700 p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => {
                  setMode('ai');
                  setSeekRequest({ time: 0, seq: Date.now() });
                }}
                className={`px-2.5 py-1 rounded-md font-bold flex items-center gap-1 transition ${
                  mode === 'ai' ? 'bg-emerald-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                <Sparkles className="w-3 h-3" />
                <span>Simulação IA (O que fazer)</span>
              </button>
              <button
                type="button"
                disabled={!replay || replay.frames.length === 0}
                onClick={() => {
                  setMode('real');
                  setSeekRequest({ time: 0, seq: Date.now() });
                }}
                className={`px-2.5 py-1 rounded-md font-bold flex items-center gap-1 transition disabled:opacity-40 ${
                  mode === 'real' ? 'bg-sky-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                <Video className="w-3 h-3" />
                <span>Real (O que fizeste)</span>
              </button>
            </div>

            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="p-4 overflow-y-auto grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* Left: Interactive 2D Radar Canvas (isolated 60fps animation state) */}
          <SimulatorCanvas
            mapSlug={mapSlug}
            playerName={playerName}
            roundNum={roundNum}
            mode={mode}
            scenario={scenario}
            replay={replay}
            loading={loading}
            error={error}
            seekRequest={seekRequest}
          />

          {/* Right: Step-by-step Tactical Breakdown */}
          <div className="lg:col-span-5 space-y-3 text-xs">
            <div className="rounded-xl bg-[#090d16] border border-slate-800 p-3.5 space-y-2">
              <p className="font-bold text-white">Resumo da Correção</p>
              <p className="text-slate-300 leading-relaxed">{scenario?.summary_pt}</p>
              {scenario?.utility_verdict_pt && (
                <div className="mt-1.5 rounded-lg bg-amber-500/10 border border-amber-500/25 px-2.5 py-1.5 text-[11px] text-amber-200">
                  <span className="font-bold">Uso de Utilitário: </span>
                  {scenario.utility_verdict_pt}
                </div>
              )}
              <div className="pt-2 border-t border-slate-800/80 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[10px] font-bold text-slate-400">Avaliar Simulação</span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={async () => {
                        await api.submitCoachingFeedback({
                          match_id: matchId,
                          player_name: playerName || 'XGundiX',
                          map_slug: mapSlug,
                          target_type: 'simulation',
                          target_ref: `R${roundNum}`,
                          rating: 1,
                          comment_pt: simFbNote.trim(),
                          context_snippet: scenario?.summary_pt || improvementText,
                        });
                        setSimFbNote('');
                        setSimFbMsg('👍 Guardado!');
                      }}
                      className="px-2 py-0.5 rounded bg-emerald-600/20 hover:bg-emerald-600/40 text-emerald-300 border border-emerald-500/30 text-[10px] font-bold"
                    >
                      👍 Boa
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.submitCoachingFeedback({
                          match_id: matchId,
                          player_name: playerName || 'XGundiX',
                          map_slug: mapSlug,
                          target_type: 'simulation',
                          target_ref: `R${roundNum}`,
                          rating: -1,
                          comment_pt: simFbNote.trim(),
                          context_snippet: scenario?.summary_pt || improvementText,
                        });
                        setSimFbNote('');
                        setSimFbMsg('👎 Guardado! A regenerar...');
                        setRefreshTick((t) => t + 1);
                      }}
                      className="px-2 py-0.5 rounded bg-rose-600/20 hover:bg-rose-600/40 text-rose-300 border border-rose-500/30 text-[10px] font-bold"
                    >
                      👎 Corrigir
                    </button>
                  </div>
                </div>
                <input
                  type="text"
                  value={simFbNote}
                  onChange={(e) => setSimFbNote(e.target.value)}
                  placeholder="Nota opcional (ex.: 'Não usar flash aqui')..."
                  className="w-full rounded bg-[#0e131e] border border-slate-700 px-2 py-1 text-[10px] text-slate-200 placeholder:text-slate-500"
                />
                {simFbMsg && <p className="text-[10px] text-sky-300">{simFbMsg}</p>}
              </div>
            </div>

            {scenario?.win_prediction && (
              <div className="rounded-xl bg-[#090d16] border border-emerald-500/30 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <p className="font-bold text-emerald-300">Previsão de Sucesso da Jogada</p>
                  <span className="font-mono text-xs font-black text-emerald-400">
                    +{scenario.win_prediction.delta_pct}%
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
                  <div className="rounded-lg bg-[#0e131e] border border-slate-800 p-2">
                    <span className="text-slate-400 block text-[10px]">Cenário Real</span>
                    <span className="text-rose-300 font-bold text-sm">
                      {scenario.win_prediction.real_win_pct}%
                    </span>
                  </div>
                  <div className="rounded-lg bg-[#0e131e] border border-emerald-500/30 p-2">
                    <span className="text-slate-400 block text-[10px]">Com Simulação</span>
                    <span className="text-emerald-300 font-bold text-sm">
                      {scenario.win_prediction.simulated_win_pct}%
                    </span>
                  </div>
                </div>
                <ul className="space-y-0.5 text-[11px] text-slate-300">
                  {scenario.win_prediction.factors_pt.map((f, i) => (
                    <li key={i}>• {f}</li>
                  ))}
                </ul>
              </div>
            )}

            {scenario && scenario.routes.length > 0 && (
              <div className="rounded-xl bg-[#090d16] border border-slate-800 p-3.5 space-y-2">
                <p className="font-bold text-sky-300">Forma de Entrar (Rotas)</p>
                <ul className="space-y-1.5">
                  {scenario.routes.map((r, i) => (
                    <li key={i} className="flex items-center gap-2 text-slate-200">
                      <span className="px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-300 font-mono text-[10px]">
                        {r.role}
                      </span>
                      <span>{r.label_pt}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {scenario && scenario.utilities.length > 0 && (
              <div className="rounded-xl bg-[#090d16] border border-slate-800 p-3.5 space-y-2">
                <p className="font-bold text-amber-300">Utilitários &amp; Timings</p>
                <div className="space-y-1.5">
                  {scenario.utilities.map((u, i) => (
                    <div key={i} className="rounded-lg bg-[#0e131e] border border-slate-800 p-2 space-y-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setMode('ai');
                          setSeekRequest({ time: Math.max(0, u.throw_sec), seq: Date.now() });
                        }}
                        className="w-full text-left hover:bg-slate-800/40 rounded flex items-center justify-between gap-2 transition"
                      >
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-white">{u.type}</span>
                            {u.throw_type && (
                              <span className="px-1.5 py-0.5 rounded bg-violet-500/20 text-violet-300 text-[10px] font-semibold">
                                {u.throw_type}
                              </span>
                            )}
                            {(u.callout_from || u.callout_to) && (
                              <span className="text-[10px] text-sky-300 font-semibold">
                                {u.callout_from || '?'} → {u.callout_to || '?'}
                              </span>
                            )}
                          </div>
                          <p className="text-slate-300 mt-0.5">{u.note_pt}</p>
                        </div>
                        <span className="font-mono text-[10px] text-amber-300 shrink-0">
                          {u.throw_sec.toFixed(1)}s → {u.detonate_sec.toFixed(1)}s
                        </span>
                      </button>

                      {u.utility_id != null && (
                        <div className="flex items-center justify-end gap-2 pt-1 border-t border-slate-800/70">
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                const res = await api.getPracticeLineupCfg(u.utility_id!);
                                try {
                                  if (navigator.clipboard) {
                                    await navigator.clipboard.writeText(res.console_one_liner);
                                  }
                                } catch {
                                  // Clipboard permission may be denied; still proceed with .cfg download
                                }
                                const blob = new Blob([res.cfg_text], { type: 'text/plain;charset=utf-8' });
                                const url = URL.createObjectURL(blob);
                                const a = document.createElement('a');
                                a.href = url;
                                a.download = res.filename;
                                a.click();
                                URL.revokeObjectURL(url);
                                setCopiedUtilIdx(i);
                                setTimeout(() => setCopiedUtilIdx(null), 3000);
                              } catch {
                                // ignore API fetch error
                              }
                            }}
                            className="px-2 py-0.5 rounded bg-emerald-600/25 hover:bg-emerald-600/40 border border-emerald-500/40 text-emerald-200 text-[10px] font-semibold transition"
                          >
                            {copiedUtilIdx === i ? '✓ .cfg descarregado & copiado!' : 'Treinar este utilitário no CS2 (.cfg)'}
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="rounded-xl bg-[#090d16] border border-slate-800 p-3 text-[11px] text-slate-400 space-y-1">
              <div className="font-semibold text-slate-300">Legenda no Radar:</div>
              <div className="flex flex-wrap gap-3">
                <span className="text-cyan-300">● Tu</span>
                <span className="text-sky-400">● Colega / Rota</span>
                <span className="text-rose-400">● Inimigo</span>
                <span className="text-slate-300">◌ Smoke</span>
                <span className="text-yellow-300">◌ Flash</span>
                <span className="text-orange-400">◌ Molotov</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
