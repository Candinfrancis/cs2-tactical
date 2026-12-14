import { useEffect, useState } from 'react';
import { Bot, Coins, Crosshair, RefreshCw, Shield, Sparkles, Target, Trophy } from 'lucide-react';
import type { AiStatus, BuyTierType, EconomyRecommendation, ProMetaBenchmark, SideType } from '../types';
import { api } from '../api';

interface EconomyPanelProps {
  mapSlug: string;
  side: SideType;
  externalRecommendation: EconomyRecommendation | null;
  gsiMoney: number | null;
  onJumpToSmokeDestination?: (destCallout: string) => void;
}

const BUY_PRESETS: Array<{ tier: BuyTierType; label: string; defaultMoney: number; accent: string }> = [
  { tier: 'ECO', label: 'Eco', defaultMoney: 1600, accent: 'hover:border-slate-400' },
  { tier: 'FORCE_BUY', label: 'Force Buy', defaultMoney: 2300, accent: 'hover:border-orange-400' },
  { tier: 'HALF_BUY', label: 'Half Buy', defaultMoney: 3200, accent: 'hover:border-sky-400' },
  { tier: 'FULL_BUY', label: 'Full Buy', defaultMoney: 4800, accent: 'hover:border-emerald-400' },
];

export function EconomyPanel({
  mapSlug,
  side,
  externalRecommendation,
  gsiMoney,
  onJumpToSmokeDestination,
}: EconomyPanelProps) {
  const [money, setMoney] = useState<number>(4800);
  const [scoreUs, setScoreUs] = useState<number>(3);
  const [scoreThem, setScoreThem] = useState<number>(2);
  const [lossBonusLevel, setLossBonusLevel] = useState<number>(1);
  const [tierOverride, setTierOverride] = useState<BuyTierType | null>(null);
  const [hasArmor, setHasArmor] = useState(false);
  const [hasDefuseKit, setHasDefuseKit] = useState(false);
  const [useAi, setUseAi] = useState(false);
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [proMetaList, setProMetaList] = useState<ProMetaBenchmark[]>([]);
  const [syncingFaceit, setSyncingFaceit] = useState(false);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);
  const [rec, setRec] = useState<EconomyRecommendation | null>(externalRecommendation);
  const [loading, setLoading] = useState(false);

  const roundNumber = scoreUs + scoreThem + 1;

  useEffect(() => {
    api.getAiStatus().then(setAiStatus).catch(() => {});
  }, []);

  useEffect(() => {
    api
      .getProMeta(mapSlug, side)
      .then(setProMetaList)
      .catch(() => setProMetaList([]));
  }, [mapSlug, side]);

  const activeProMeta =
    proMetaList.find((p) => p.buy_tier === (rec?.buy_tier ?? 'FULL_BUY')) ?? proMetaList[0] ?? null;

  const handleSyncFaceit = async () => {
    setSyncingFaceit(true);
    setSyncMsg(null);
    try {
      const res = await api.syncFaceitTop();
      setSyncMsg(res.message_pt);
      const refreshed = await api.getProMeta(mapSlug, side);
      setProMetaList(refreshed);
    } catch (err) {
      setSyncMsg(err instanceof Error ? err.message : 'Erro ao sincronizar FACEIT');
    } finally {
      setSyncingFaceit(false);
    }
  };

  // Sync live GSI updates when they arrive
  useEffect(() => {
    if (externalRecommendation) {
      setRec(externalRecommendation);
      setMoney(externalRecommendation.money);
      setScoreUs(externalRecommendation.score_us);
      setScoreThem(externalRecommendation.score_them);
    }
  }, [externalRecommendation]);

  useEffect(() => {
    if (typeof gsiMoney === 'number') {
      setMoney(gsiMoney);
    }
  }, [gsiMoney]);

  // Recompute recommendation when controls change
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .recommendEconomy(
        {
          map_slug: mapSlug,
          side,
          money,
          buy_tier_override: tierOverride,
          round_number: roundNumber,
          score_us: scoreUs,
          score_them: scoreThem,
          loss_bonus_level: lossBonusLevel,
          has_armor: hasArmor,
          has_defuse_kit: side === 'CT' ? hasDefuseKit : false,
        },
        useAi
      )
      .then((res) => {
        if (!cancelled) setRec(res);
      })
      .catch(() => {
        // handled quietly in UI
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [mapSlug, side, money, tierOverride, roundNumber, scoreUs, scoreThem, lossBonusLevel, hasArmor, hasDefuseKit, useAi]);

  const handlePresetClick = (tier: BuyTierType, presetMoney: number) => {
    setTierOverride(tier);
    setMoney(presetMoney);
  };

  return (
    <section className="bg-hud-panel border border-hud-border rounded-xl flex flex-col overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-hud-border flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Coins className="w-4 h-4 text-amber-400" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
            Decisão Económica & FACEIT Meta
          </h2>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setUseAi((v) => !v)}
            title={
              aiStatus?.ai_configured
                ? `Usar IA (${aiStatus.ai_provider}/${aiStatus.ai_model})`
                : 'Configura API key no .env para ativar IA'
            }
            className={`px-2 py-1 rounded-md text-[11px] font-bold border flex items-center gap-1 transition ${
              useAi
                ? 'bg-violet-500 text-white border-violet-300'
                : 'bg-hud-bg text-slate-400 border-hud-border hover:text-slate-200'
            }`}
          >
            <Bot className="w-3.5 h-3.5" />
            <span>IA {useAi ? 'ON' : 'OFF'}</span>
          </button>

          <button
            type="button"
            onClick={handleSyncFaceit}
            disabled={syncingFaceit}
            title="Sincronizar Top Performers EU via FACEIT Data API v4"
            className="px-2 py-1 rounded-md text-[11px] font-bold bg-orange-500/15 hover:bg-orange-500/25 text-orange-300 border border-orange-500/40 flex items-center gap-1 transition disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${syncingFaceit ? 'animate-spin' : ''}`} />
            <span>Sync FACEIT</span>
          </button>
        </div>
      </div>

      <div className="p-4 space-y-4">
        {/* Match Context: Round, Score (Us - Them) & Loss Bonus */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 bg-hud-bg/80 border border-hud-border rounded-lg p-2.5">
          {/* Score & Round */}
          <div className="flex items-center justify-between gap-2">
            <div className="text-[11px] font-mono text-slate-400">
              <span className="text-amber-300 font-bold">R{roundNumber}</span>
              {roundNumber === 1 || roundNumber === 13 ? ' · PISTOL' : ''}
              {roundNumber === 12 || roundNumber === 24 ? ' · ÚLTIMA' : ''}
            </div>
            <div className="flex items-center gap-1.5 text-xs font-mono">
              <span className="text-emerald-400 font-bold">NÓS</span>
              <button
                type="button"
                onClick={() => setScoreUs((v) => Math.max(0, v - 1))}
                className="w-5 h-5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
              >
                -
              </button>
              <span className="w-5 text-center font-extrabold text-white">{scoreUs}</span>
              <button
                type="button"
                onClick={() => {
                  setScoreUs((v) => v + 1);
                  setLossBonusLevel((lb) => Math.max(0, lb - 1));
                }}
                className="w-5 h-5 rounded bg-emerald-500/20 hover:bg-emerald-500/40 text-emerald-300"
              >
                +
              </button>
              <span className="text-slate-500">:</span>
              <button
                type="button"
                onClick={() => setScoreThem((v) => Math.max(0, v - 1))}
                className="w-5 h-5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
              >
                -
              </button>
              <span className="w-5 text-center font-extrabold text-white">{scoreThem}</span>
              <button
                type="button"
                onClick={() => {
                  setScoreThem((v) => v + 1);
                  setLossBonusLevel((lb) => Math.min(4, lb + 1));
                }}
                className="w-5 h-5 rounded bg-rose-500/20 hover:bg-rose-500/40 text-rose-300"
              >
                +
              </button>
              <span className="text-rose-400 font-bold">ELES</span>
            </div>
          </div>

          {/* Loss Bonus Level Selector */}
          <div className="flex items-center justify-between gap-2 sm:border-l sm:border-hud-border sm:pl-2.5">
            <span className="text-[11px] font-mono text-slate-400">
              Loss Bonus: <span className="text-amber-300 font-bold">${1400 + lossBonusLevel * 500}</span>
            </span>
            <div className="flex items-center gap-1">
              {[0, 1, 2, 3, 4].map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setLossBonusLevel(lvl)}
                  title={`Nível ${lvl}: $${1400 + lvl * 500}`}
                  className={`w-5 h-5 rounded text-[10px] font-mono font-bold border transition ${
                    lvl <= lossBonusLevel
                      ? 'bg-amber-400 text-slate-950 border-amber-200'
                      : 'bg-slate-900 text-slate-500 border-slate-700 hover:border-slate-500'
                  }`}
                >
                  {lvl}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* 1-Click Buy Tier Presets */}
        <div className="grid grid-cols-4 gap-1.5">
          {BUY_PRESETS.map((p) => {
            const active = rec?.buy_tier === p.tier;
            return (
              <button
                key={p.tier}
                type="button"
                onClick={() => handlePresetClick(p.tier, p.defaultMoney)}
                className={`py-2 px-2 rounded-lg border text-xs font-bold transition text-center ${
                  active
                    ? 'bg-amber-500 text-slate-950 border-amber-300 shadow'
                    : `bg-hud-bg text-slate-300 border-hud-border ${p.accent}`
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>

        {/* Money Slider + Equipment Checkboxes */}
        <div className="bg-hud-bg/80 border border-hud-border rounded-lg p-3 space-y-2.5">
          <div className="flex items-center justify-between">
            <label htmlFor="money-slider" className="text-xs font-semibold text-slate-300">
              Dinheiro na Ronda
            </label>
            <div className="flex items-center gap-2">
              {tierOverride && (
                <button
                  type="button"
                  onClick={() => setTierOverride(null)}
                  className="text-[10px] font-mono text-amber-400 hover:underline"
                >
                  Auto
                </button>
              )}
              <span className="text-lg font-mono font-extrabold text-emerald-400">
                ${money}
              </span>
            </div>
          </div>

          <input
            id="money-slider"
            type="range"
            min={0}
            max={10000}
            step={100}
            value={money}
            onChange={(e) => {
              setTierOverride(null);
              setMoney(Number(e.target.value));
            }}
            className="w-full accent-amber-400 cursor-pointer"
          />

          <div className="flex items-center gap-4 text-xs text-slate-300 pt-0.5">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={hasArmor}
                onChange={(e) => setHasArmor(e.target.checked)}
                className="accent-amber-400 rounded"
              />
              <span>Já tenho Colete</span>
            </label>
            {side === 'CT' && (
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={hasDefuseKit}
                  onChange={(e) => setHasDefuseKit(e.target.checked)}
                  className="accent-sky-400 rounded"
                />
                <span>Já tenho Kit</span>
              </label>
            )}
          </div>
        </div>

        {/* Recommendation Output */}
        {rec && (
          <div className={`space-y-3 transition-opacity ${loading ? 'opacity-60' : 'opacity-100'}`}>
            {/* Loadout Grid */}
            <div className="grid grid-cols-3 gap-2">
              <div className="bg-hud-card border border-hud-border rounded-lg p-2.5">
                <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                  <Crosshair className="w-3 h-3 text-amber-400" /> Primária
                </div>
                <div className="text-sm font-extrabold text-white mt-1 truncate">
                  {rec.primary_weapon}
                </div>
              </div>

              <div className="bg-hud-card border border-hud-border rounded-lg p-2.5">
                <div className="text-[10px] font-mono uppercase text-slate-400">Secundária</div>
                <div className="text-sm font-bold text-slate-200 mt-1 truncate">
                  {rec.secondary_weapon}
                </div>
              </div>

              <div className="bg-hud-card border border-hud-border rounded-lg p-2.5">
                <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                  <Shield className="w-3 h-3 text-sky-400" /> Proteção
                </div>
                <div className="text-xs font-bold text-slate-200 mt-1.5 truncate">{rec.armor}</div>
              </div>
            </div>

            {/* Utility Chips + Cost */}
            <div className="flex flex-wrap items-center justify-between gap-2 bg-hud-card/60 border border-hud-border rounded-lg px-3 py-2">
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[10px] font-mono uppercase text-slate-400 mr-1">Util:</span>
                {rec.utility_loadout.length > 0 ? (
                  rec.utility_loadout.map((u, idx) => (
                    <span
                      key={`${u}-${idx}`}
                      className="px-2 py-0.5 rounded bg-slate-800 border border-slate-600 text-[11px] font-semibold text-slate-100"
                    >
                      {u}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-500">Nenhuma (poupar)</span>
                )}
              </div>
              <div className="text-xs font-mono text-slate-300">
                Custo: <span className="text-amber-300 font-bold">${rec.estimated_cost}</span> · Sobra:{' '}
                <span className="text-emerald-400 font-bold">${rec.remaining_money}</span> · Próx. mín:{' '}
                <span className="text-sky-300 font-bold">${rec.next_round_min_money}</span>
              </div>
            </div>

            {/* Tactical Route & Priority Utility */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <div className="p-3 rounded-lg bg-sky-500/10 border border-sky-500/30">
                <div className="text-[10px] font-mono uppercase text-sky-300 flex items-center gap-1 font-bold">
                  <Target className="w-3.5 h-3.5" /> Posição / Rota
                </div>
                <p className="text-xs font-bold text-slate-100 mt-1">{rec.recommended_position}</p>
              </div>

              <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30">
                <div className="text-[10px] font-mono uppercase text-amber-300 flex items-center gap-1 font-bold">
                  <Sparkles className="w-3.5 h-3.5" /> Utilitário Prioritário
                </div>
                <p className="text-xs font-bold text-slate-100 mt-1">{rec.priority_utility}</p>
              </div>
            </div>

            {/* Reasoning */}
            <p className="text-xs text-slate-300 leading-relaxed bg-hud-bg/60 border border-hud-border/70 rounded-lg p-2.5">
              {rec.reasoning_pt}
            </p>

            {/* FACEIT Top Performers Meta Card */}
            {activeProMeta && (
              <div className="rounded-lg border border-orange-500/35 bg-orange-500/5 p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-orange-300">
                    <Trophy className="w-3.5 h-3.5" />
                    <span>
                      FACEIT Top Performers ({mapSlug.toUpperCase()} · {side})
                    </span>
                  </div>
                  <span className="text-[10px] font-mono text-slate-400">
                    WR {activeProMeta.win_rate_pct}% · UtilDmg {activeProMeta.avg_utility_dmg} ·{' '}
                    {activeProMeta.sample_matches} jogos
                  </span>
                </div>

                {activeProMeta.priority_smokes.length > 0 && (
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-[10px] font-mono uppercase text-slate-400">
                      Top Smokes:
                    </span>
                    {activeProMeta.priority_smokes.map((sm) => (
                      <button
                        key={sm}
                        type="button"
                        onClick={() => onJumpToSmokeDestination?.(sm)}
                        className="px-2 py-0.5 rounded-full bg-orange-500/15 hover:bg-orange-400 hover:text-slate-950 border border-orange-500/40 text-[11px] font-semibold text-orange-200 transition"
                        title={`Abrir lineup para ${sm}`}
                      >
                        {sm}
                      </button>
                    ))}
                  </div>
                )}

                <p className="text-[11px] text-slate-300 leading-relaxed">
                  {activeProMeta.notes_pt}
                </p>

                {syncMsg && (
                  <p className="text-[11px] font-mono text-amber-300 bg-hud-bg/80 border border-hud-border rounded px-2 py-1">
                    {syncMsg}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
