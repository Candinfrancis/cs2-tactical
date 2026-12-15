import { useEffect, useMemo, useState } from 'react';
import {
  Eye,
  EyeOff,
  Filter,
  Flame,
  Info,
  MapPin,
  Sparkles,
  Star,
  Target,
  Wind,
  Zap,
} from 'lucide-react';
import type { Callout, Lineup, SideType, UtilityType } from '../types';
import { MapFloorplanSvg } from './MapFloorplanSvg';

interface TacticalRadarProps {
  mapSlug: string;
  mapName: string;
  callouts: Callout[];
  lineups: Lineup[];
  allMapLineups: Lineup[];
  selectedCallout: Callout | null;
  selectedLineup: Lineup | null;
  sideFilter: SideType | 'ALL';
  onSideFilterChange: (side: SideType | 'ALL') => void;
  utilityFilter: UtilityType | 'ALL';
  onUtilityFilterChange: (utility: UtilityType | 'ALL') => void;
  favoritesOnly: boolean;
  onToggleFavoritesOnly: () => void;
  favoritesCount: number;
  onSelectCallout: (callout: Callout) => void;
  onFilterLineupsByCallout: (calloutName: string) => void;
  onSelectDestination: (toCallout: string, firstLineup: Lineup) => void;
  onSelectOriginLineup: (lineup: Lineup) => void;
}

type RadarMode = 'nades' | 'callouts';

function nadePinStyle(type: UtilityType, selected: boolean): string {
  const ring = selected ? 'ring-2 ring-white scale-110' : '';
  switch (type) {
    case 'SMOKE':
      return `bg-slate-100 text-slate-950 border-slate-300 shadow-slate-200/30 ${ring}`;
    case 'MOLOTOV':
      return `bg-orange-500 text-slate-950 border-orange-200 shadow-orange-500/40 ${ring}`;
    case 'FLASH':
      return `bg-yellow-300 text-slate-950 border-yellow-100 shadow-yellow-300/40 ${ring}`;
    case 'HE':
      return `bg-rose-500 text-white border-rose-200 shadow-rose-500/40 ${ring}`;
  }
}

function NadePinIcon({ type, className = 'w-4 h-4' }: { type: UtilityType; className?: string }) {
  switch (type) {
    case 'SMOKE':
      return <Wind className={className} />;
    case 'MOLOTOV':
      return <Flame className={className} />;
    case 'FLASH':
      return <Sparkles className={className} />;
    case 'HE':
      return <Zap className={className} />;
  }
}

function computeCurvePath(x1: number, y1: number, x2: number, y2: number): string {
  const mx = (x1 + x2) / 2;
  const my = (y1 + y2) / 2;
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  // Subtle perpendicular offset for an arched grenade arc
  const bend = Math.min(8, len * 0.18);
  const cx = mx - (dy / len) * bend;
  const cy = my + (dx / len) * bend;
  return `M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}`;
}

export function TacticalRadar({
  mapSlug,
  mapName,
  callouts,
  lineups,
  allMapLineups,
  selectedCallout,
  selectedLineup,
  sideFilter,
  onSideFilterChange,
  utilityFilter,
  onUtilityFilterChange,
  favoritesOnly,
  onToggleFavoritesOnly,
  favoritesCount,
  onSelectCallout,
  onFilterLineupsByCallout,
  onSelectDestination,
  onSelectOriginLineup,
}: TacticalRadarProps) {
  const [mode, setMode] = useState<RadarMode>('nades');
  const [bgError, setBgError] = useState(false);
  const [showLabels, setShowLabels] = useState(true);

  useEffect(() => {
    setBgError(false);
  }, [mapSlug]);

  const calloutByName = useMemo(() => {
    const map = new Map<string, Callout>();
    for (const c of callouts) {
      map.set(c.name_en.toLowerCase(), c);
    }
    return map;
  }, [callouts]);

  // Utility counts for the radar filter bar
  const utilCounts = useMemo(() => {
    const counts: Record<UtilityType, number> = { SMOKE: 0, MOLOTOV: 0, FLASH: 0, HE: 0 };
    for (const lu of allMapLineups) {
      if (sideFilter !== 'ALL' && lu.side !== sideFilter) continue;
      counts[lu.utility_type] += 1;
    }
    return counts;
  }, [allMapLineups, sideFilter]);

  // Group filtered lineups by destination callout
  const landingSpots = useMemo(() => {
    const groups = new Map<string, { callout: Callout; lineups: Lineup[] }>();
    for (const lu of lineups) {
      const dest = calloutByName.get(lu.to_callout.toLowerCase());
      if (!dest) continue;
      const key = dest.name_en.toLowerCase();
      const existing = groups.get(key);
      if (existing) {
        existing.lineups.push(lu);
      } else {
        groups.set(key, { callout: dest, lineups: [lu] });
      }
    }
    return Array.from(groups.values());
  }, [lineups, calloutByName]);

  // All throw origin spots for the currently selected destination
  const originOptionsForSelectedDest = useMemo(() => {
    if (!selectedLineup || selectedLineup.map_slug !== mapSlug) return [];
    const destLower = selectedLineup.to_callout.toLowerCase();
    const seen = new Set<string>();
    const results: Array<{ callout: Callout; lineup: Lineup }> = [];
    for (const lu of lineups) {
      if (lu.to_callout.toLowerCase() !== destLower) continue;
      const fromC = calloutByName.get(lu.from_callout.toLowerCase());
      if (!fromC || seen.has(fromC.name_en.toLowerCase())) continue;
      seen.add(fromC.name_en.toLowerCase());
      results.push({ callout: fromC, lineup: lu });
    }
    return results;
  }, [selectedLineup, mapSlug, lineups, calloutByName]);

  const selectedDestCallout = useMemo(() => {
    if (!selectedLineup || selectedLineup.map_slug !== mapSlug) return null;
    return calloutByName.get(selectedLineup.to_callout.toLowerCase()) ?? null;
  }, [selectedLineup, mapSlug, calloutByName]);

  return (
    <section className="bg-[#0d111a] border border-slate-800/90 rounded-2xl flex flex-col overflow-hidden shadow-2xl">
      {/* csnades.gg-style Integrated Filter Dock */}
      <div className="px-4 py-3 border-b border-slate-800/80 bg-[#101521] flex flex-wrap items-center justify-between gap-2">
        {/* Utility Type Pills */}
        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            type="button"
            onClick={() => onUtilityFilterChange('ALL')}
            className={`px-2.5 py-1.5 rounded-lg text-xs font-bold border transition ${
              utilityFilter === 'ALL'
                ? 'bg-white text-slate-950 border-white shadow'
                : 'bg-[#090c13] text-slate-400 border-slate-800 hover:text-white hover:border-slate-600'
            }`}
          >
            Todas
          </button>

          {(
            [
              { type: 'SMOKE' as const, label: 'Smoke', activeClass: 'bg-slate-200 text-slate-950 border-white' },
              { type: 'MOLOTOV' as const, label: 'Molotov', activeClass: 'bg-orange-500 text-slate-950 border-orange-300' },
              { type: 'FLASH' as const, label: 'Flash', activeClass: 'bg-yellow-300 text-slate-950 border-yellow-100' },
              { type: 'HE' as const, label: 'HE', activeClass: 'bg-rose-500 text-white border-rose-300' },
            ]
          ).map((u) => (
            <button
              key={u.type}
              type="button"
              onClick={() => onUtilityFilterChange(utilityFilter === u.type ? 'ALL' : u.type)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-bold border flex items-center gap-1.5 transition ${
                utilityFilter === u.type
                  ? `${u.activeClass} shadow`
                  : 'bg-[#090c13] text-slate-300 border-slate-800 hover:border-slate-600'
              }`}
            >
              <NadePinIcon type={u.type} className="w-3.5 h-3.5" />
              <span>{u.label}</span>
              <span className="text-[10px] font-mono opacity-75">{utilCounts[u.type]}</span>
            </button>
          ))}
        </div>

        {/* Right Controls: Side + Favorites + Mode */}
        <div className="flex items-center gap-1.5 flex-wrap">
          {/* Side Filter */}
          <div className="flex items-center bg-[#090c13] p-0.5 rounded-lg border border-slate-800 text-[11px] font-bold">
            {(['ALL', 'TR', 'CT'] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => onSideFilterChange(s)}
                className={`px-2 py-1 rounded-md transition ${
                  sideFilter === s
                    ? s === 'CT'
                      ? 'bg-sky-400 text-slate-950'
                      : s === 'TR'
                        ? 'bg-amber-400 text-slate-950'
                        : 'bg-slate-200 text-slate-950'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {s === 'ALL' ? 'ALL' : s === 'TR' ? 'T' : 'CT'}
              </button>
            ))}
          </div>

          {/* Favorites Toggle */}
          <button
            type="button"
            onClick={onToggleFavoritesOnly}
            className={`px-2.5 py-1.5 rounded-lg text-xs font-bold border flex items-center gap-1 transition ${
              favoritesOnly
                ? 'bg-amber-400 text-slate-950 border-amber-200 shadow'
                : 'bg-[#090c13] text-slate-300 border-slate-800 hover:border-amber-400/60'
            }`}
            title="Mostrar apenas lineups favoritas"
          >
            <Star className={`w-3.5 h-3.5 ${favoritesOnly ? 'fill-slate-950' : 'text-amber-400'}`} />
            <span className="font-mono text-[11px]">{favoritesCount}</span>
          </button>

          {/* Mode Toggle: Nades vs Callouts */}
          <div className="flex items-center bg-[#090c13] p-0.5 rounded-lg border border-slate-800 text-[11px] font-bold">
            <button
              type="button"
              onClick={() => setMode('nades')}
              className={`px-2.5 py-1 rounded-md flex items-center gap-1 transition ${
                mode === 'nades' ? 'bg-amber-400 text-slate-950' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Target className="w-3 h-3" />
              <span>Nades</span>
            </button>
            <button
              type="button"
              onClick={() => setMode('callouts')}
              className={`px-2.5 py-1 rounded-md flex items-center gap-1 transition ${
                mode === 'callouts' ? 'bg-emerald-400 text-slate-950' : 'text-slate-400 hover:text-white'
              }`}
            >
              <MapPin className="w-3 h-3" />
              <span>Callouts</span>
            </button>
          </div>

          <button
            type="button"
            onClick={() => setShowLabels((v) => !v)}
            className="p-1.5 rounded-lg bg-[#090c13] border border-slate-800 hover:border-slate-600 text-slate-300"
            title="Mostrar/Ocultar pins no radar"
          >
            {showLabels ? <Eye className="w-3.5 h-3.5 text-emerald-400" /> : <EyeOff className="w-3.5 h-3.5 text-slate-500" />}
          </button>
        </div>
      </div>

      {/* Large Edge-to-Edge CS2 Radar Stage */}
      <div className="w-full bg-[radial-gradient(circle_at_center,#111827_0%,#06080d_85%)] flex items-center justify-center p-3">
        <div className="relative aspect-square w-full max-w-[680px] rounded-xl overflow-hidden select-none">
          {/* Official CS2 Radar PNG */}
          {!bgError && (
            <img
              src={`/radars/${mapSlug}.png`}
              alt={`${mapName} official CS2 radar`}
              onError={() => setBgError(true)}
              className="absolute inset-0 w-full h-full object-contain pointer-events-none drop-shadow-[0_0_24px_rgba(0,0,0,0.8)]"
            />
          )}

          {bgError && (
            <svg viewBox="0 0 100 100" className="absolute inset-0 w-full h-full pointer-events-none">
              <MapFloorplanSvg mapSlug={mapSlug} />
            </svg>
          )}

          {/* Curved Grenade Trajectory Arcs (Every Throw Position -> Selected Landing Spot) */}
          {mode === 'nades' && selectedDestCallout && originOptionsForSelectedDest.length > 0 && (
            <svg
              viewBox="0 0 100 100"
              className="absolute inset-0 w-full h-full pointer-events-none z-10"
              preserveAspectRatio="none"
            >
              <defs>
                <marker
                  id="csnades-arrow"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="4"
                  markerHeight="4"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#fbbf24" />
                </marker>
              </defs>
              {originOptionsForSelectedDest.map(({ callout: origC, lineup: origLu }) => {
                const isSelectedPath = selectedLineup?.id === origLu.id;
                const d = computeCurvePath(
                  origC.radar_x,
                  origC.radar_y,
                  selectedDestCallout.radar_x,
                  selectedDestCallout.radar_y
                );
                return (
                  <path
                    key={`arc-${origC.id}`}
                    d={d}
                    fill="none"
                    stroke={isSelectedPath ? '#fbbf24' : '#38bdf8'}
                    strokeWidth={isSelectedPath ? '0.95' : '0.55'}
                    strokeDasharray={isSelectedPath ? '2.2 1.2' : '1.4 1.4'}
                    strokeOpacity={isSelectedPath ? 0.95 : 0.6}
                    markerEnd={isSelectedPath ? 'url(#csnades-arrow)' : undefined}
                  />
                );
              })}
            </svg>
          )}

          {/* Throw Origin Nodes ("Onde ficas") */}
          {showLabels &&
            mode === 'nades' &&
            originOptionsForSelectedDest.map(({ callout: origC, lineup: origLu }) => {
              const isCurrentOrigin =
                selectedLineup?.from_callout.toLowerCase() === origC.name_en.toLowerCase();
              return (
                <button
                  key={`orig-${origC.id}`}
                  type="button"
                  onClick={() => onSelectOriginLineup(origLu)}
                  style={{ left: `${origC.radar_x}%`, top: `${origC.radar_y}%` }}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 flex flex-col items-center focus:outline-none transition-transform ${
                    isCurrentOrigin ? 'z-30 scale-110' : 'z-25 hover:scale-110'
                  }`}
                  title={`Lançar de ${origC.name_en} → ${origLu.to_callout}`}
                >
                  <span
                    className={`w-4 h-4 rounded-full border-2 shadow-lg flex items-center justify-center ${
                      isCurrentOrigin
                        ? 'bg-sky-400 border-white ring-4 ring-sky-400/30'
                        : 'bg-sky-500/90 border-sky-100 hover:bg-sky-300'
                    }`}
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-slate-950" />
                  </span>
                  <span
                    className={`mt-0.5 px-1.5 py-0.5 rounded-md text-[9px] font-mono font-extrabold whitespace-nowrap shadow-xl border ${
                      isCurrentOrigin
                        ? 'bg-sky-400 text-slate-950 border-white'
                        : 'bg-slate-950/90 text-sky-200 border-sky-500/60'
                    }`}
                  >
                    {origC.name_en}
                  </span>
                </button>
              );
            })}

          {/* Landing Spot Icons ("Onde cai a Nade") */}
          {showLabels &&
            mode === 'nades' &&
            landingSpots.map(({ callout, lineups: spotLineups }) => {
              const isSelectedDest =
                selectedLineup?.to_callout.toLowerCase() === callout.name_en.toLowerCase();
              const primaryType = spotLineups[0].utility_type;

              return (
                <button
                  key={`nade-${callout.id}`}
                  type="button"
                  onClick={() => {
                    onSelectCallout(callout);
                    onSelectDestination(callout.name_en, spotLineups[0]);
                  }}
                  style={{ left: `${callout.radar_x}%`, top: `${callout.radar_y}%` }}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 group flex flex-col items-center focus:outline-none transition-transform ${
                    isSelectedDest ? 'z-30' : 'z-20 hover:z-30 hover:scale-110'
                  }`}
                  title={`${callout.name_en} (${callout.name_pt}) — ${spotLineups.length} lineup(s)`}
                >
                  {isSelectedDest && (
                    <span className="absolute w-11 h-11 rounded-full bg-amber-400/35 animate-ping pointer-events-none" />
                  )}
                  <span
                    className={`w-8 h-8 rounded-full border-2 flex items-center justify-center shadow-xl relative transition ${nadePinStyle(
                      primaryType,
                      isSelectedDest
                    )}`}
                  >
                    <NadePinIcon type={primaryType} className="w-4 h-4" />
                    {spotLineups.length > 1 && (
                      <span className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-amber-400 text-slate-950 text-[9px] font-black flex items-center justify-center border border-slate-950 shadow">
                        {spotLineups.length}
                      </span>
                    )}
                  </span>
                  <span
                    className={`mt-1 px-1.5 py-0.5 rounded-md text-[10px] font-extrabold tracking-wide whitespace-nowrap leading-none shadow-lg border ${
                      isSelectedDest
                        ? 'bg-amber-400 text-slate-950 border-white'
                        : 'bg-slate-950/90 text-slate-100 border-slate-700 group-hover:border-amber-400'
                    }`}
                  >
                    {callout.name_en}
                  </span>
                </button>
              );
            })}

          {/* Callouts Mode */}
          {showLabels &&
            mode === 'callouts' &&
            callouts.map((c) => {
              const isSelected = selectedCallout?.id === c.id;
              const dotColor =
                c.side_relevance === 'CT'
                  ? 'bg-sky-400 border-sky-100'
                  : c.side_relevance === 'TR'
                    ? 'bg-amber-400 border-amber-100'
                    : 'bg-emerald-400 border-emerald-100';

              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => onSelectCallout(c)}
                  style={{ left: `${c.radar_x}%`, top: `${c.radar_y}%` }}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 group flex flex-col items-center focus:outline-none transition-transform ${
                    isSelected ? 'z-20 scale-110' : 'z-10 hover:z-20 hover:scale-105'
                  }`}
                  title={`${c.name_en} (${c.name_pt})`}
                >
                  {isSelected && (
                    <span className="absolute w-7 h-7 rounded-full bg-amber-400/40 animate-ping pointer-events-none" />
                  )}
                  <span
                    className={`w-2.5 h-2.5 rounded-full border shadow-md ${dotColor} ${
                      isSelected ? 'ring-2 ring-white' : ''
                    }`}
                  />
                  <span
                    className={`mt-0.5 px-1.5 py-0.5 rounded text-[10px] font-extrabold tracking-wide whitespace-nowrap leading-none shadow-lg border ${
                      isSelected
                        ? 'bg-amber-400 text-slate-950 border-white'
                        : 'bg-slate-950/90 text-white border-slate-700 group-hover:border-amber-400'
                    }`}
                  >
                    {c.name_en}
                  </span>
                </button>
              );
            })}

          {/* Floating Bottom Hint */}
          <div className="absolute bottom-2.5 left-2.5 right-2.5 flex items-center justify-between pointer-events-none">
            <div className="flex items-center gap-3 px-3 py-1.5 rounded-lg bg-slate-950/85 backdrop-blur border border-slate-800 text-[11px] font-mono text-slate-300">
              {mode === 'nades' ? (
                <>
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-sky-400 border border-white" /> Origem
                  </span>
                  <span className="text-amber-300">→ Clica no destino onde queres a nade</span>
                </>
              ) : (
                <>
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-full bg-sky-400" /> CT
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-full bg-amber-400" /> T
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="w-2 h-2 rounded-full bg-emerald-400" /> Ambos
                  </span>
                </>
              )}
            </div>

            {landingSpots.length === 0 && mode === 'nades' && (
              <div className="px-3 py-1.5 rounded-lg bg-slate-950/90 border border-slate-700 text-[11px] text-amber-300 font-semibold">
                Sem nades para este filtro — clica em "+ Nova Lineup" à direita!
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Callout Detail Footer (shown in Callouts mode) */}
      {mode === 'callouts' && selectedCallout && (
        <div className="p-4 border-t border-slate-800 bg-[#111622] space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-lg font-black text-amber-400">{selectedCallout.name_en}</span>
              <span className="text-xs px-2 py-0.5 rounded-md bg-slate-800 text-slate-200 font-semibold">
                PT: {selectedCallout.name_pt}
              </span>
              {selectedCallout.aliases_en.length > 0 && (
                <span className="text-[11px] font-mono text-slate-400">
                  ({selectedCallout.aliases_en.join(' · ')})
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => {
                setMode('nades');
                onFilterLineupsByCallout(selectedCallout.name_en);
              }}
              className="px-3 py-1.5 rounded-lg bg-amber-400 hover:bg-amber-300 text-slate-950 text-xs font-bold flex items-center gap-1.5 transition"
            >
              <Filter className="w-3.5 h-3.5" />
              <span>Ver Nades</span>
            </button>
          </div>
          <p className="text-xs text-slate-300">{selectedCallout.description_pt}</p>
          {selectedCallout.tip_pt && (
            <div className="flex items-start gap-2 p-2 rounded-lg bg-emerald-500/10 border border-emerald-500/25 text-xs text-emerald-200">
              <Info className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>{selectedCallout.tip_pt}</span>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
