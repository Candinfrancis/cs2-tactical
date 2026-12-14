import { useEffect, useMemo, useState } from 'react';
import {
  Compass,
  Eye,
  EyeOff,
  Filter,
  Flame,
  Info,
  MapPin,
  Search,
  Sparkles,
  Target,
  Wind,
  Zap,
} from 'lucide-react';
import type { Callout, Lineup, UtilityType } from '../types';
import { MapFloorplanSvg } from './MapFloorplanSvg';

interface TacticalRadarProps {
  mapSlug: string;
  mapName: string;
  callouts: Callout[];
  lineups: Lineup[];
  selectedCallout: Callout | null;
  selectedLineup: Lineup | null;
  onSelectCallout: (callout: Callout) => void;
  onFilterLineupsByCallout: (calloutName: string) => void;
  onSelectDestination: (toCallout: string, firstLineup: Lineup) => void;
  onSelectOriginLineup: (lineup: Lineup) => void;
}

type RadarMode = 'callouts' | 'nades';

function nadePinColor(type: UtilityType): string {
  switch (type) {
    case 'SMOKE':
      return 'bg-slate-200 text-slate-950 border-white';
    case 'MOLOTOV':
      return 'bg-orange-500 text-slate-950 border-orange-200';
    case 'FLASH':
      return 'bg-yellow-300 text-slate-950 border-yellow-100';
    case 'HE':
      return 'bg-rose-500 text-white border-rose-200';
  }
}

function NadePinIcon({ type }: { type: UtilityType }) {
  switch (type) {
    case 'SMOKE':
      return <Wind className="w-3.5 h-3.5" />;
    case 'MOLOTOV':
      return <Flame className="w-3.5 h-3.5" />;
    case 'FLASH':
      return <Sparkles className="w-3.5 h-3.5" />;
    case 'HE':
      return <Zap className="w-3.5 h-3.5" />;
  }
}

export function TacticalRadar({
  mapSlug,
  mapName,
  callouts,
  lineups,
  selectedCallout,
  selectedLineup,
  onSelectCallout,
  onFilterLineupsByCallout,
  onSelectDestination,
  onSelectOriginLineup,
}: TacticalRadarProps) {
  const [mode, setMode] = useState<RadarMode>('nades');
  const [search, setSearch] = useState('');
  const [bgError, setBgError] = useState(false);
  const [showLabels, setShowLabels] = useState(true);

  useEffect(() => {
    setBgError(false);
  }, [mapSlug]);

  // Lookup callout coordinates by EN name (case-insensitive)
  const calloutByName = useMemo(() => {
    const map = new Map<string, Callout>();
    for (const c of callouts) {
      map.set(c.name_en.toLowerCase(), c);
    }
    return map;
  }, [callouts]);

  const filteredCallouts = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return callouts;
    return callouts.filter(
      (c) =>
        c.name_en.toLowerCase().includes(q) ||
        c.name_pt.toLowerCase().includes(q) ||
        c.aliases_en.some((a) => a.toLowerCase().includes(q))
    );
  }, [callouts, search]);

  // Group lineups by destination callout (where the nade lands)
  const landingSpots = useMemo(() => {
    const q = search.trim().toLowerCase();
    const groups = new Map<string, { callout: Callout; lineups: Lineup[] }>();

    for (const lu of lineups) {
      const dest = calloutByName.get(lu.to_callout.toLowerCase());
      if (!dest) continue;
      if (
        q &&
        !dest.name_en.toLowerCase().includes(q) &&
        !dest.name_pt.toLowerCase().includes(q) &&
        !lu.title.toLowerCase().includes(q)
      ) {
        continue;
      }
      const key = dest.name_en.toLowerCase();
      const existing = groups.get(key);
      if (existing) {
        existing.lineups.push(lu);
      } else {
        groups.set(key, { callout: dest, lineups: [lu] });
      }
    }
    return Array.from(groups.values());
  }, [lineups, calloutByName, search]);

  // Compute throw trajectory line (from_callout -> to_callout) + all origin spots for selected destination
  const trajectory = useMemo(() => {
    if (!selectedLineup || selectedLineup.map_slug !== mapSlug) return null;
    const fromC = calloutByName.get(selectedLineup.from_callout.toLowerCase());
    const toC = calloutByName.get(selectedLineup.to_callout.toLowerCase());
    if (!fromC || !toC) return null;
    return { fromC, toC };
  }, [selectedLineup, mapSlug, calloutByName]);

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

  return (
    <section className="bg-hud-panel border border-hud-border rounded-xl flex flex-col overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-hud-border flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Compass className="w-4 h-4 text-emerald-400" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
            Radar CS2 — {mapName}
          </h2>
        </div>

        {/* Mode Switcher: Onde cai a Nade vs Callouts */}
        <div className="flex items-center gap-1 bg-hud-bg p-0.5 rounded-lg border border-hud-border text-xs font-bold">
          <button
            type="button"
            onClick={() => setMode('nades')}
            className={`px-2.5 py-1 rounded-md flex items-center gap-1.5 transition ${
              mode === 'nades'
                ? 'bg-amber-400 text-slate-950 shadow'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Target className="w-3.5 h-3.5" />
            <span>Onde cai a Nade ({landingSpots.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setMode('callouts')}
            className={`px-2.5 py-1 rounded-md flex items-center gap-1.5 transition ${
              mode === 'callouts'
                ? 'bg-emerald-400 text-slate-950 shadow'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <MapPin className="w-3.5 h-3.5" />
            <span>Callouts ({filteredCallouts.length})</span>
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowLabels((v) => !v)}
            className="px-2 py-1 rounded-md bg-hud-bg border border-hud-border hover:border-slate-500 text-xs text-slate-300 flex items-center gap-1 transition"
            title="Mostrar ou ocultar pins no radar"
          >
            {showLabels ? (
              <Eye className="w-3.5 h-3.5 text-emerald-400" />
            ) : (
              <EyeOff className="w-3.5 h-3.5 text-slate-500" />
            )}
          </button>

          <div className="relative w-40 sm:w-44">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Procurar CT, Window..."
              className="w-full bg-hud-bg border border-hud-border focus:border-emerald-400/70 focus:outline-none rounded-md pl-8 pr-2.5 py-1 text-xs text-slate-100 placeholder:text-slate-500"
            />
          </div>
        </div>
      </div>

      {/* Interactive Radar Viewport */}
      <div className="w-full bg-[#070a10] flex items-center justify-center p-2">
        <div className="relative aspect-square w-full max-w-[560px] bg-[#0b0f17] rounded-lg overflow-hidden select-none border border-hud-border/60">
          {/* Official CS2 Radar PNG */}
          {!bgError && (
            <img
              src={`/radars/${mapSlug}.png`}
              alt={`${mapName} official CS2 radar`}
              onError={() => setBgError(true)}
              className="absolute inset-0 w-full h-full object-contain pointer-events-none"
            />
          )}

          {/* Fallback SVG only if PNG fails to load */}
          {bgError && (
            <svg
              viewBox="0 0 100 100"
              className="absolute inset-0 w-full h-full pointer-events-none"
              preserveAspectRatio="none"
            >
              <MapFloorplanSvg mapSlug={mapSlug} />
            </svg>
          )}

          {/* Active Lineup Throw Trajectory Arrow (From -> To) */}
          {trajectory && (
            <svg
              viewBox="0 0 100 100"
              className="absolute inset-0 w-full h-full pointer-events-none z-10"
              preserveAspectRatio="none"
            >
              <defs>
                <marker
                  id="nade-arrow"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="4.5"
                  markerHeight="4.5"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#fbbf24" />
                </marker>
              </defs>
              {/* Origin circle (where you stand) */}
              <circle
                cx={trajectory.fromC.radar_x}
                cy={trajectory.fromC.radar_y}
                r="2.1"
                fill="#0ea5e9"
                stroke="#ffffff"
                strokeWidth="0.6"
              />
              {/* Dashed trajectory line */}
              <line
                x1={trajectory.fromC.radar_x}
                y1={trajectory.fromC.radar_y}
                x2={trajectory.toC.radar_x}
                y2={trajectory.toC.radar_y}
                stroke="#fbbf24"
                strokeWidth="0.85"
                strokeDasharray="2 1.2"
                markerEnd="url(#nade-arrow)"
              />
            </svg>
          )}

          {/* Empty state hint */}
          {callouts.length === 0 && (
            <div className="absolute bottom-3 left-1/2 -translate-x-1/2 px-3 py-1.5 rounded-lg bg-slate-950/90 border border-hud-border flex items-center gap-2 text-xs text-slate-300 whitespace-nowrap">
              <MapPin className="w-3.5 h-3.5 text-amber-400 shrink-0" />
              <span>Radar oficial carregado · Callouts EN/PT ainda por adicionar neste mapa</span>
            </div>
          )}

          {/* Clickable Blue Origin Pins ("De onde lanças") for the currently selected destination */}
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
                  title={`Lançar de ${origC.name_en} (${origC.name_pt}) → ${origLu.to_callout}`}
                >
                  <span
                    className={`px-1.5 py-0.5 rounded-full text-[9px] font-mono font-black border shadow-xl whitespace-nowrap ${
                      isCurrentOrigin
                        ? 'bg-sky-400 text-slate-950 border-white ring-2 ring-sky-300/60'
                        : 'bg-sky-900/95 text-sky-100 border-sky-400 hover:bg-sky-400 hover:text-slate-950'
                    }`}
                  >
                    DE: {origC.name_en}
                  </span>
                </button>
              );
            })}

          {/* MODE 1: NADE LANDING SPOTS ("Onde cai a Nade") */}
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
                    isSelectedDest ? 'z-30 scale-115' : 'z-20 hover:z-30 hover:scale-110'
                  }`}
                  title={`Clica para ver ${spotLineups.length} lineup(s) para ${callout.name_en} (${callout.name_pt})`}
                >
                  {isSelectedDest && (
                    <span className="absolute w-9 h-9 rounded-full bg-amber-400/45 animate-ping pointer-events-none" />
                  )}
                  <span
                    className={`w-7 h-7 rounded-full border-2 flex items-center justify-center shadow-xl relative ${nadePinColor(
                      primaryType
                    )} ${isSelectedDest ? 'ring-2 ring-amber-400' : ''}`}
                  >
                    <NadePinIcon type={primaryType} />
                    {spotLineups.length > 1 && (
                      <span className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-amber-400 text-slate-950 text-[9px] font-black flex items-center justify-center border border-slate-950">
                        {spotLineups.length}
                      </span>
                    )}
                  </span>
                  <span
                    className={`mt-1 px-1.5 py-0.5 rounded text-[10px] font-extrabold tracking-wide whitespace-nowrap leading-none shadow-lg border ${
                      isSelectedDest
                        ? 'bg-amber-400 text-slate-950 border-white'
                        : 'bg-slate-950/92 text-white border-slate-600 group-hover:border-amber-400'
                    }`}
                  >
                    {callout.name_en}
                  </span>
                </button>
              );
            })}

          {/* MODE 2: ALL CALLOUTS */}
          {showLabels &&
            mode === 'callouts' &&
            filteredCallouts.map((c) => {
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
                        : 'bg-slate-950/90 text-white border-slate-600/90 group-hover:border-amber-400 group-hover:text-amber-200'
                    }`}
                  >
                    {c.name_en}
                  </span>
                </button>
              );
            })}

          {/* Legend */}
          <div className="absolute bottom-2 left-2 flex items-center gap-3 px-2.5 py-1 rounded-md bg-slate-950/90 border border-hud-border text-[10px] font-mono text-slate-300 z-20">
            {mode === 'nades' ? (
              <>
                <span className="flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-sky-400" /> Onde ficas
                </span>
                <span className="flex items-center gap-1 text-amber-300">
                  → Onde cai a nade (clica no ícone)
                </span>
              </>
            ) : (
              <>
                <span className="flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-sky-400" /> CT
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-amber-400" /> TR
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-2 h-2 rounded-full bg-emerald-400" /> BOTH
                </span>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Selected Callout Detail Card */}
      <div className="p-4 border-t border-hud-border bg-hud-card/70 min-h-[135px]">
        {selectedCallout ? (
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-lg font-extrabold tracking-wide text-amber-400">
                    {selectedCallout.name_en}
                  </span>
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-200 font-semibold">
                    PT: {selectedCallout.name_pt}
                  </span>
                  <span
                    className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded ${
                      selectedCallout.side_relevance === 'CT'
                        ? 'bg-sky-500/20 text-sky-300'
                        : selectedCallout.side_relevance === 'TR'
                          ? 'bg-amber-500/20 text-amber-300'
                          : 'bg-emerald-500/20 text-emerald-300'
                    }`}
                  >
                    {selectedCallout.side_relevance}
                  </span>
                </div>
                {selectedCallout.aliases_en.length > 0 && (
                  <p className="text-[11px] font-mono text-slate-400 mt-0.5">
                    Aliases FACEIT: {selectedCallout.aliases_en.join(' · ')}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => onFilterLineupsByCallout(selectedCallout.name_en)}
                className="shrink-0 px-2.5 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 border border-slate-600 text-xs font-semibold text-slate-100 flex items-center gap-1.5 transition"
              >
                <Filter className="w-3.5 h-3.5 text-amber-400" />
                <span>Ver Lineups</span>
              </button>
            </div>

            <p className="text-xs text-slate-200 leading-relaxed">
              {selectedCallout.description_pt}
            </p>

            {selectedCallout.tip_pt && (
              <div className="flex items-start gap-2 p-2 rounded-lg bg-emerald-500/10 border border-emerald-500/25 text-xs text-emerald-200">
                <Info className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                <span>{selectedCallout.tip_pt}</span>
              </div>
            )}
          </div>
        ) : (
          <div className="h-full flex items-center justify-center text-xs text-slate-400">
            Clica num ícone de granada ou callout no radar para ver detalhes e lineups.
          </div>
        )}
      </div>
    </section>
  );
}
