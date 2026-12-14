import { useEffect, useState } from 'react';
import { Coins, Crosshair, Shield, Sparkles, Target } from 'lucide-react';
import type { BuyTierType, EconomyRecommendation, SideType } from '../types';
import { api } from '../api';

interface EconomyPanelProps {
  mapSlug: string;
  side: SideType;
  externalRecommendation: EconomyRecommendation | null;
  gsiMoney: number | null;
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
}: EconomyPanelProps) {
  const [money, setMoney] = useState<number>(4800);
  const [tierOverride, setTierOverride] = useState<BuyTierType | null>(null);
  const [hasArmor, setHasArmor] = useState(false);
  const [hasDefuseKit, setHasDefuseKit] = useState(false);
  const [rec, setRec] = useState<EconomyRecommendation | null>(externalRecommendation);
  const [loading, setLoading] = useState(false);

  // Sync live GSI updates when they arrive
  useEffect(() => {
    if (externalRecommendation) {
      setRec(externalRecommendation);
      setMoney(externalRecommendation.money);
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
      .recommendEconomy({
        map_slug: mapSlug,
        side,
        money,
        buy_tier_override: tierOverride,
        has_armor: hasArmor,
        has_defuse_kit: side === 'CT' ? hasDefuseKit : false,
      })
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
  }, [mapSlug, side, money, tierOverride, hasArmor, hasDefuseKit]);

  const handlePresetClick = (tier: BuyTierType, presetMoney: number) => {
    setTierOverride(tier);
    setMoney(presetMoney);
  };

  return (
    <section className="bg-hud-panel border border-hud-border rounded-xl flex flex-col overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-hud-border flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Coins className="w-4 h-4 text-amber-400" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
            Decisão Económica (Freeze Time)
          </h2>
        </div>
        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">
          {side} · {mapSlug.toUpperCase()}
        </span>
      </div>

      <div className="p-4 space-y-4">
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
                <span className="text-emerald-400 font-bold">${rec.remaining_money}</span>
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
          </div>
        )}
      </div>
    </section>
  );
}
