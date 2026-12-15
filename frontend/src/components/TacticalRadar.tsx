import { useEffect, useState } from 'react';
import { Eye, EyeOff, MapPin } from 'lucide-react';
import type { Callout } from '../types';

export interface HeatmapPoint {
  x: number;
  y: number;
  kind: 'kill' | 'death';
  label?: string;
}

interface TacticalRadarProps {
  mapSlug: string;
  mapName: string;
  callouts: Callout[];
  points?: HeatmapPoint[];
}

export function TacticalRadar({
  mapSlug,
  mapName,
  callouts,
  points = [],
}: TacticalRadarProps) {
  const [bgError, setBgError] = useState(false);
  const [showCallouts, setShowCallouts] = useState(true);

  useEffect(() => {
    setBgError(false);
  }, [mapSlug]);

  return (
    <section className="bg-[#0d111a] border border-slate-800/90 rounded-2xl flex flex-col overflow-hidden shadow-xl">
      <div className="px-4 py-3 border-b border-slate-800/80 bg-[#101521] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <MapPin className="w-4 h-4 text-sky-400" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
            Radar & Heatmap — {mapName}
          </h2>
        </div>

        <button
          type="button"
          onClick={() => setShowCallouts((v) => !v)}
          className="px-2.5 py-1 rounded-lg bg-[#090c13] border border-slate-800 hover:border-slate-600 text-xs text-slate-300 flex items-center gap-1.5"
        >
          {showCallouts ? <Eye className="w-3.5 h-3.5 text-emerald-400" /> : <EyeOff className="w-3.5 h-3.5 text-slate-500" />}
          <span>Callouts</span>
        </button>
      </div>

      <div className="w-full bg-[radial-gradient(circle_at_center,#111827_0%,#06080d_85%)] flex items-center justify-center p-3">
        <div className="relative aspect-square w-full max-w-[540px] rounded-xl overflow-hidden select-none">
          {!bgError && (
            <img
              src={`/radars/${mapSlug}.png`}
              alt={`${mapName} official CS2 radar`}
              onError={() => setBgError(true)}
              className="absolute inset-0 w-full h-full object-contain pointer-events-none"
            />
          )}

          {/* Heatmap Points (Kills = green, Deaths = red) */}
          {points.map((pt, idx) => (
            <div
              key={idx}
              style={{ left: `${pt.x}%`, top: `${pt.y}%` }}
              title={pt.label}
              className={`absolute -translate-x-1/2 -translate-y-1/2 w-3.5 h-3.5 rounded-full border border-white/80 shadow-lg ${
                pt.kind === 'kill' ? 'bg-emerald-400/90' : 'bg-rose-500/90'
              }`}
            />
          ))}

          {/* Callout Labels */}
          {showCallouts &&
            callouts.map((c) => (
              <div
                key={c.id}
                style={{ left: `${c.radar_x}%`, top: `${c.radar_y}%` }}
                className="absolute -translate-x-1/2 -translate-y-1/2 pointer-events-none"
              >
                <span className="px-1 py-0.5 rounded bg-slate-950/85 text-slate-100 border border-slate-700/80 text-[8px] leading-none font-bold whitespace-nowrap shadow">
                  {c.name_en}
                </span>
              </div>
            ))}
        </div>
      </div>
    </section>
  );
}
