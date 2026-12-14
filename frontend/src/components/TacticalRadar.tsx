import { useMemo, useState } from 'react';
import { Compass, Filter, Info, MapPin, Search } from 'lucide-react';
import type { Callout } from '../types';

interface TacticalRadarProps {
  mapSlug: string;
  mapName: string;
  callouts: Callout[];
  selectedCallout: Callout | null;
  onSelectCallout: (callout: Callout) => void;
  onFilterLineupsByCallout: (calloutName: string) => void;
}

const SITE_MARKERS: Record<string, Array<{ label: string; x: number; y: number }>> = {
  mirage: [
    { label: 'B SITE', x: 25, y: 23 },
    { label: 'MID', x: 54, y: 46 },
    { label: 'A SITE', x: 55, y: 73 },
  ],
  inferno: [
    { label: 'B SITE', x: 46, y: 20 },
    { label: 'MID', x: 52, y: 61 },
    { label: 'A SITE', x: 79, y: 65 },
  ],
};

export function TacticalRadar({
  mapSlug,
  mapName,
  callouts,
  selectedCallout,
  onSelectCallout,
  onFilterLineupsByCallout,
}: TacticalRadarProps) {
  const [search, setSearch] = useState('');
  const [bgError, setBgError] = useState(false);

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

  const siteMarkers = SITE_MARKERS[mapSlug] ?? [];

  return (
    <section className="bg-hud-panel border border-hud-border rounded-xl flex flex-col overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-hud-border flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Compass className="w-4 h-4 text-emerald-400" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
            Radar Tático — {mapName}
          </h2>
          <span className="text-[11px] font-mono text-slate-400">
            ({filteredCallouts.length} callouts EN/PT)
          </span>
        </div>

        <div className="relative w-52">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filtrar callout EN/PT..."
            className="w-full bg-hud-bg border border-hud-border focus:border-emerald-400/70 focus:outline-none rounded-md pl-8 pr-2.5 py-1 text-xs text-slate-100 placeholder:text-slate-500"
          />
        </div>
      </div>

      {/* Interactive Radar Viewport */}
      <div className="relative aspect-square w-full max-h-[540px] bg-[#0b0f17] overflow-hidden select-none">
        {/* Optional real radar PNG if user places one in frontend/public/radars/<map>.png */}
        {!bgError && (
          <img
            src={`/radars/${mapSlug}.png`}
            alt={`${mapName} radar`}
            onError={() => setBgError(true)}
            className="absolute inset-0 w-full h-full object-contain opacity-35 pointer-events-none"
          />
        )}

        {/* Tactical SVG Grid + Site Zones */}
        <svg
          viewBox="0 0 100 100"
          className="absolute inset-0 w-full h-full pointer-events-none"
          preserveAspectRatio="none"
        >
          <defs>
            <pattern id="tactical-grid" width="10" height="10" patternUnits="userSpaceOnUse">
              <path
                d="M 10 0 L 0 0 0 10"
                fill="none"
                stroke="#1e293b"
                strokeWidth="0.25"
              />
            </pattern>
          </defs>
          <rect width="100" height="100" fill="url(#tactical-grid)" />
          <line x1="50" y1="0" x2="50" y2="100" stroke="#334155" strokeWidth="0.25" strokeDasharray="1.5 1.5" />
          <line x1="0" y1="50" x2="100" y2="50" stroke="#334155" strokeWidth="0.25" strokeDasharray="1.5 1.5" />

          {siteMarkers.map((site) => (
            <g key={site.label}>
              <circle
                cx={site.x}
                cy={site.y}
                r="7.5"
                fill="rgba(245, 158, 11, 0.06)"
                stroke="rgba(245, 158, 11, 0.25)"
                strokeWidth="0.35"
                strokeDasharray="1.5 1"
              />
              <text
                x={site.x}
                y={site.y + 0.8}
                textAnchor="middle"
                fill="rgba(245, 158, 11, 0.35)"
                fontSize="2.6"
                fontWeight="700"
                fontFamily="monospace"
              >
                {site.label}
              </text>
            </g>
          ))}
        </svg>

        {/* Empty state for maps without seed yet */}
        {callouts.length === 0 && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center p-6">
            <MapPin className="w-8 h-8 text-slate-600 mb-2" />
            <p className="text-sm font-semibold text-slate-300">
              Sem callouts carregados para {mapName}
            </p>
            <p className="text-xs text-slate-500 mt-1 max-w-xs">
              Seleciona <span className="text-amber-400 font-semibold">Mirage</span> ou{' '}
              <span className="text-amber-400 font-semibold">Inferno</span> (já populados na Fase 1) ou adiciona novos callouts via API.
            </p>
          </div>
        )}

        {/* Callout Nodes */}
        {filteredCallouts.map((c) => {
          const isSelected = selectedCallout?.id === c.id;
          const dotColor =
            c.side_relevance === 'CT'
              ? 'bg-sky-400 border-sky-200'
              : c.side_relevance === 'TR'
                ? 'bg-amber-400 border-amber-200'
                : 'bg-emerald-400 border-emerald-200';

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
                <span className="absolute w-7 h-7 rounded-full bg-amber-400/30 animate-ping pointer-events-none" />
              )}
              <span
                className={`w-2.5 h-2.5 rounded-full border shadow ${dotColor} ${
                  isSelected ? 'ring-2 ring-white' : ''
                }`}
              />
              <span
                className={`mt-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wide whitespace-nowrap leading-none shadow-md border ${
                  isSelected
                    ? 'bg-amber-400 text-slate-950 border-amber-200'
                    : 'bg-slate-950/90 text-slate-100 border-slate-700/80 group-hover:border-amber-400/80 group-hover:text-amber-200'
                }`}
              >
                {c.name_en}
              </span>
            </button>
          );
        })}

        {/* Legend */}
        <div className="absolute bottom-2 left-2 flex items-center gap-3 px-2.5 py-1 rounded-md bg-slate-950/85 border border-hud-border text-[10px] font-mono text-slate-400">
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-sky-400" /> CT
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-amber-400" /> TR
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-emerald-400" /> BOTH
          </span>
        </div>
      </div>

      {/* Selected Callout Detail Card */}
      <div className="p-4 border-t border-hud-border bg-hud-card/70 min-h-[145px]">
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
            Clica num callout no radar para ver a tradução PT, descrição visual e dica tática.
          </div>
        )}
      </div>
    </section>
  );
}
