import type { Callout, DemoEventXY, DuelFocusResponse } from '../types';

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

interface HeatmapPanelProps {
  mapSlug: string;
  playerName: string;
  onlySelectedPlayer: boolean;
  onToggleOnlySelectedPlayer: () => void;
  showKills: boolean;
  onToggleKills: () => void;
  showDeaths: boolean;
  onToggleDeaths: () => void;
  showUtility: boolean;
  onToggleUtility: () => void;
  showCallouts: boolean;
  onToggleCallouts: () => void;
  budgetFilter: 'ALL' | 'FULL_BUY' | 'HALF_BUY' | 'FORCE_BUY' | 'ECO';
  onChangeBudgetFilter: (tier: 'ALL' | 'FULL_BUY' | 'HALF_BUY' | 'FORCE_BUY' | 'ECO') => void;
  timeFilter: 'ALL' | 'EARLY_20S' | 'MID_ROUND' | 'LATE_ROUND';
  onChangeTimeFilter: (tw: 'ALL' | 'EARLY_20S' | 'MID_ROUND' | 'LATE_ROUND') => void;
  mapCallouts: Callout[];
  visiblePoints: DemoEventXY[];
  duelFocus: DuelFocusResponse | null;
  duelLoading: boolean;
  onOpenDuelFocus: (eventId: number) => void;
  onClearDuelFocus: () => void;
}

export function HeatmapPanel({
  mapSlug,
  playerName,
  onlySelectedPlayer,
  onToggleOnlySelectedPlayer,
  showKills,
  onToggleKills,
  showDeaths,
  onToggleDeaths,
  showUtility,
  onToggleUtility,
  showCallouts,
  onToggleCallouts,
  budgetFilter,
  onChangeBudgetFilter,
  timeFilter,
  onChangeTimeFilter,
  mapCallouts,
  visiblePoints,
  duelFocus,
  duelLoading,
  onOpenDuelFocus,
  onClearDuelFocus,
}: HeatmapPanelProps) {
  return (
    <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-white">Heatmap Real — {mapSlug.toUpperCase()}</h3>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <button
            type="button"
            onClick={onToggleOnlySelectedPlayer}
            className={`px-2 py-0.5 rounded border font-semibold ${
              onlySelectedPlayer
                ? 'bg-amber-500/20 border-amber-500/50 text-amber-300'
                : 'bg-slate-900 border-slate-700 text-slate-400'
            }`}
          >
            {onlySelectedPlayer ? `Só ${playerName}` : 'Todos'}
          </button>
          <button
            type="button"
            onClick={onToggleKills}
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
            onClick={onToggleDeaths}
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
            onClick={onToggleUtility}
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
            onClick={onToggleCallouts}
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
              onClick={() => onChangeBudgetFilter(tier)}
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
              onClick={() => onChangeTimeFilter(key)}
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
          src={`/radars/${mapSlug}.png`}
          alt={`Radar ${mapSlug}`}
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
                onClick={isClickable ? () => onOpenDuelFocus(pt.id) : undefined}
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
            <circle cx={duelFocus.you_point.x} cy={duelFocus.you_point.y} r="2.2" fill="#34d399" stroke="#ffffff" strokeWidth="0.5" />
            <text x={duelFocus.you_point.x} y={Math.max(4, duelFocus.you_point.y - 3)} textAnchor="middle" fontSize="2.3" fill="#6ee7b7" fontWeight="bold">
              Tu ({duelFocus.you_point.callout})
            </text>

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
                <circle cx={duelFocus.opponent_point.x} cy={duelFocus.opponent_point.y} r="2.2" fill="#f43f5e" stroke="#ffffff" strokeWidth="0.5" />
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
              onClick={onClearDuelFocus}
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
  );
}
