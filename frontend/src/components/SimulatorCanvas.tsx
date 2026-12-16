import { useEffect, useMemo, useRef, useState } from 'react';
import { Pause, Play, RotateCcw } from 'lucide-react';
import type { RoundReplayResponse, SimKeyframe, SimulationScenario } from '../types';

function interpolateKeyframes(
  keyframes: SimKeyframe[],
  t: number
): {
  x: number;
  y: number;
  yaw: number;
  z: number | null;
  alive: boolean;
} {
  if (keyframes.length === 0) return { x: 50, y: 50, yaw: 0, z: null, alive: true };
  if (t <= keyframes[0].t) {
    const k = keyframes[0];
    return { x: k.x, y: k.y, yaw: k.yaw ?? 0, z: k.z ?? null, alive: k.alive !== false };
  }
  const last = keyframes[keyframes.length - 1];
  if (t >= last.t) {
    return {
      x: last.x,
      y: last.y,
      yaw: last.yaw ?? 0,
      z: last.z ?? null,
      alive: last.alive !== false,
    };
  }

  for (let i = 0; i < keyframes.length - 1; i++) {
    const a = keyframes[i];
    const b = keyframes[i + 1];
    if (t >= a.t && t <= b.t) {
      const span = Math.max(0.0001, b.t - a.t);
      const alpha = (t - a.t) / span;
      return {
        x: a.x + (b.x - a.x) * alpha,
        y: a.y + (b.y - a.y) * alpha,
        yaw: a.yaw + (b.yaw - a.yaw) * alpha,
        z: a.z ?? b.z ?? null,
        alive: a.alive !== false,
      };
    }
  }
  return {
    x: last.x,
    y: last.y,
    yaw: last.yaw ?? 0,
    z: last.z ?? null,
    alive: last.alive !== false,
  };
}

interface SimulatorCanvasProps {
  mapSlug: string;
  playerName: string;
  roundNum: number;
  mode: 'ai' | 'real';
  scenario: SimulationScenario | null;
  replay: RoundReplayResponse | null;
  loading: boolean;
  error: string | null;
  seekRequest: { time: number; seq: number } | null;
}

export function SimulatorCanvas({
  mapSlug,
  playerName,
  roundNum,
  mode,
  scenario,
  replay,
  loading,
  error,
  seekRequest,
}: SimulatorCanvasProps) {
  const [playing, setPlaying] = useState(true);
  const [loop, setLoop] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const [currentTime, setCurrentTime] = useState(0);
  const rafRef = useRef<number | null>(null);
  const lastTsRef = useRef<number | null>(null);

  useEffect(() => {
    if (loading) {
      setCurrentTime(0);
      setPlaying(true);
    }
  }, [loading, mode]);

  useEffect(() => {
    if (seekRequest) {
      setCurrentTime(Math.max(0, seekRequest.time));
      setPlaying(true);
    }
  }, [seekRequest]);

  const maxDuration = useMemo(() => {
    if (mode === 'real') {
      return Math.max(4, replay?.duration_sec ?? 15);
    }
    return Math.max(4, scenario?.duration_sec ?? 14);
  }, [mode, replay, scenario]);

  useEffect(() => {
    if (!playing || loading) {
      lastTsRef.current = null;
      return;
    }
    const tickLoop = (ts: number) => {
      if (lastTsRef.current !== null) {
        const dt = ((ts - lastTsRef.current) / 1000) * speed;
        setCurrentTime((prev) => {
          const next = prev + dt;
          if (next >= maxDuration) {
            if (loop) return 0;
            setPlaying(false);
            return maxDuration;
          }
          return next;
        });
      }
      lastTsRef.current = ts;
      rafRef.current = requestAnimationFrame(tickLoop);
    };
    rafRef.current = requestAnimationFrame(tickLoop);
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      lastTsRef.current = null;
    };
  }, [playing, loop, speed, maxDuration, loading]);

  const realPlayersAtTime = useMemo(() => {
    if (!replay || replay.frames.length === 0) return [];
    const frames = replay.frames;
    let idx = 0;
    for (let i = 0; i < frames.length - 1; i++) {
      if (frames[i + 1].t_sec <= currentTime) idx = i + 1;
      else break;
    }
    const fA = frames[idx];
    const fB = frames[Math.min(idx + 1, frames.length - 1)];
    const span = Math.max(0.001, fB.t_sec - fA.t_sec);
    const alpha = fB === fA ? 0 : Math.max(0, Math.min(1, (currentTime - fA.t_sec) / span));

    const bMap = new Map(fB.players.map((p) => [p.player_name, p]));
    return fA.players.map((pa) => {
      const pb = bMap.get(pa.player_name) ?? pa;
      return {
        name: pa.player_name,
        side: pa.side,
        x: pa.x + (pb.x - pa.x) * alpha,
        y: pa.y + (pb.y - pa.y) * alpha,
        yaw: pa.yaw,
        z: pa.z ?? pb.z ?? null,
        isAlive: pa.is_alive,
        isYou: pa.player_name.toLowerCase() === playerName.toLowerCase(),
      };
    });
  }, [replay, currentTime, playerName]);

  const activeCaption = useMemo(() => {
    if (mode === 'real') {
      return `Replay Real da Ronda ${roundNum} (${currentTime.toFixed(1)}s) — observa o teu posicionamento vs. equipa.`;
    }
    if (!scenario || scenario.captions.length === 0) return scenario?.summary_pt ?? '';
    let latest = scenario.captions[0].text_pt;
    for (const c of scenario.captions) {
      if (c.t <= currentTime) latest = c.text_pt;
    }
    return latest;
  }, [mode, scenario, currentTime, roundNum]);

  const youZ =
    mode === 'real'
      ? (realPlayersAtTime.find((p) => p.isYou)?.z ?? null)
      : (() => {
          const youActor = scenario?.players.find((p) => p.role === 'YOU');
          return youActor ? interpolateKeyframes(youActor.keyframes, currentTime).z : null;
        })();
  const isLower =
    youZ != null &&
    ((mapSlug === 'nuke' && youZ < -495) || (mapSlug === 'vertigo' && youZ < 11700));
  const layerSlug = isLower ? `${mapSlug}_lower` : mapSlug;

  return (
    <div className="lg:col-span-7 space-y-3">
      <div className="relative aspect-square w-full max-w-[560px] mx-auto rounded-xl overflow-hidden bg-[#06080d] border border-slate-800 select-none">
        <img
          src={`/radars/${layerSlug}.png`}
          alt={`Radar ${mapSlug}`}
          onError={(e) => {
            const img = e.currentTarget;
            if (!img.src.endsWith(`/radars/${mapSlug}.png`)) {
              img.src = `/radars/${mapSlug}.png`;
            }
          }}
          className="absolute inset-0 w-full h-full object-contain opacity-90 pointer-events-none"
        />
        {(mapSlug === 'nuke' || mapSlug === 'vertigo') && youZ != null && (
          <span className="absolute top-2 left-2 z-10 px-1.5 py-0.5 rounded bg-slate-900/90 border border-slate-700 text-[10px] font-bold text-sky-300">
            {isLower ? 'Lower' : 'Upper'}
          </span>
        )}

        {loading && (
          <div className="absolute inset-0 bg-black/60 flex items-center justify-center text-xs text-sky-300 font-mono">
            A preparar simulação tática 2D...
          </div>
        )}

        {error && (
          <div className="absolute inset-0 bg-black/70 flex items-center justify-center p-4 text-xs text-rose-300 font-mono text-center">
            {error}
          </div>
        )}

        {!loading && !error && (
          <svg viewBox="0 0 100 100" className="absolute inset-0 w-full h-full pointer-events-none">
            <defs>
              <marker id="entryArrow" markerWidth="3" markerHeight="3" refX="2" refY="1.5" orient="auto">
                <polygon points="0 0, 3 1.5, 0 3" fill="#38bdf8" />
              </marker>
              <marker id="utilArrow" markerWidth="2.5" markerHeight="2.5" refX="1.8" refY="1.25" orient="auto">
                <polygon points="0 0, 2.5 1.25, 0 2.5" fill="#fbbf24" />
              </marker>
            </defs>

            {mode === 'ai' &&
              scenario?.routes.map((route, idx) => {
                const d = route.points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ');
                return (
                  <g key={idx}>
                    <path
                      d={d}
                      fill="none"
                      stroke="#38bdf8"
                      strokeWidth="0.75"
                      strokeDasharray="1.8 1.2"
                      strokeOpacity="0.85"
                      markerEnd="url(#entryArrow)"
                    />
                    {route.points[0] && (
                      <circle cx={route.points[0].x} cy={route.points[0].y} r="1.2" fill="#38bdf8" opacity="0.8" />
                    )}
                  </g>
                );
              })}

            {mode === 'ai' &&
              scenario?.shot_exchanges?.map((sh, idx) => {
                const visible = Math.abs(currentTime - sh.t) <= 0.65;
                if (!visible) return null;
                const strokeCol = sh.shooter_role === 'ENEMY' ? '#fb7185' : '#22d3ee';
                return (
                  <g key={`shot-${idx}`}>
                    <line
                      x1={sh.from_x}
                      y1={sh.from_y}
                      x2={sh.to_x}
                      y2={sh.to_y}
                      stroke={strokeCol}
                      strokeWidth={sh.headshot ? '0.75' : '0.45'}
                      strokeOpacity="0.9"
                    />
                    {sh.hit && <circle cx={sh.to_x} cy={sh.to_y} r="1.4" fill={strokeCol} fillOpacity="0.75" />}
                  </g>
                );
              })}

            {mode === 'ai' &&
              scenario?.utilities.map((u, idx) => {
                const inFlight = currentTime >= u.throw_sec && currentTime < u.detonate_sec;
                const activeEffect = currentTime >= u.detonate_sec && currentTime <= u.detonate_sec + u.duration_sec;
                const flightAlpha = inFlight
                  ? Math.min(1, (currentTime - u.throw_sec) / Math.max(0.1, u.detonate_sec - u.throw_sec))
                  : 0;
                const traj = u.trajectory && u.trajectory.length >= 2 ? u.trajectory : null;
                let projX = u.from_x + (u.to_x - u.from_x) * flightAlpha;
                let projY = u.from_y + (u.to_y - u.from_y) * flightAlpha;
                if (traj && inFlight) {
                  for (let ti = 0; ti < traj.length - 1; ti++) {
                    const ta = traj[ti];
                    const tb = traj[ti + 1];
                    if (flightAlpha >= ta.t && flightAlpha <= tb.t) {
                      const a = (flightAlpha - ta.t) / Math.max(0.001, tb.t - ta.t);
                      projX = ta.x + (tb.x - ta.x) * a;
                      projY = ta.y + (tb.y - ta.y) * a;
                      break;
                    }
                  }
                }

                const lineStroke =
                  u.type === 'SMOKE'
                    ? '#cbd5e1'
                    : u.type === 'FLASH'
                      ? '#fde047'
                      : u.type === 'MOLOTOV'
                        ? '#fb923c'
                        : '#f87171';

                const dist = Math.hypot(u.to_x - u.from_x, u.to_y - u.from_y);
                const useSkyboxArc = !traj && u.type === 'SMOKE' && dist > 16;
                const midX = (u.from_x + u.to_x) / 2;
                const midY = (u.from_y + u.to_y) / 2 - Math.min(10, dist * 0.25);
                const arcPath = `M ${u.from_x} ${u.from_y} Q ${midX} ${midY} ${u.to_x} ${u.to_y}`;

                return (
                  <g key={idx}>
                    {traj ? (
                      <polyline
                        points={traj.map((pt) => `${pt.x},${pt.y}`).join(' ')}
                        fill="none"
                        stroke={lineStroke}
                        strokeWidth={inFlight ? '0.65' : '0.38'}
                        strokeDasharray="1.4 0.8"
                        strokeOpacity={inFlight ? 0.95 : 0.55}
                        markerEnd="url(#utilArrow)"
                      />
                    ) : useSkyboxArc ? (
                      <path
                        d={arcPath}
                        fill="none"
                        stroke={lineStroke}
                        strokeWidth={inFlight ? '0.65' : '0.35'}
                        strokeDasharray="1.4 1"
                        strokeOpacity={inFlight ? 0.95 : 0.45}
                        markerEnd="url(#utilArrow)"
                      />
                    ) : (
                      <line
                        x1={u.from_x}
                        y1={u.from_y}
                        x2={u.to_x}
                        y2={u.to_y}
                        stroke={lineStroke}
                        strokeWidth={inFlight ? '0.65' : '0.35'}
                        strokeDasharray="1.4 1"
                        strokeOpacity={inFlight ? 0.95 : 0.4}
                        markerEnd="url(#utilArrow)"
                      />
                    )}

                    {inFlight && (
                      <circle cx={projX} cy={projY} r="1.1" fill={lineStroke} stroke="#000" strokeWidth="0.25" />
                    )}

                    {activeEffect && u.type === 'SMOKE' && (
                      <g>
                        <circle
                          cx={u.to_x}
                          cy={u.to_y}
                          r={scenario?.smoke_radius_pct ?? 3.22}
                          fill="#94a3b8"
                          fillOpacity="0.62"
                          stroke="#f8fafc"
                          strokeWidth="0.4"
                          strokeDasharray="0.9 0.6"
                        />
                        <text x={u.to_x} y={u.to_y + 0.55} textAnchor="middle" fontSize="1.65" fill="#ffffff" fontWeight="bold">
                          SMOKE
                        </text>
                      </g>
                    )}

                    {activeEffect && u.type === 'FLASH' && (
                      <g>
                        <circle
                          cx={u.to_x}
                          cy={u.to_y}
                          r="2.4"
                          fill="#fef08a"
                          fillOpacity="0.5"
                          stroke="#facc15"
                          strokeWidth="0.45"
                        />
                        <text x={u.to_x} y={u.to_y + 0.5} textAnchor="middle" fontSize="1.5" fill="#fef9c3" fontWeight="bold">
                          FLASH
                        </text>
                      </g>
                    )}

                    {activeEffect && u.type === 'MOLOTOV' && (
                      <g>
                        <circle
                          cx={u.to_x}
                          cy={u.to_y}
                          r={scenario?.molotov_radius_pct ?? 2.64}
                          fill="#f97316"
                          fillOpacity="0.52"
                          stroke="#fb923c"
                          strokeWidth="0.4"
                        />
                        <text x={u.to_x} y={u.to_y + 0.5} textAnchor="middle" fontSize="1.5" fill="#ffedd5" fontWeight="bold">
                          MOLO
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

            {mode === 'real' &&
              replay?.events.map((ev, i) => {
                const fill =
                  ev.event_type === 'KILL'
                    ? '#34d399'
                    : ev.event_type === 'DEATH'
                      ? '#f43f5e'
                      : ev.event_type === 'SMOKE'
                        ? '#cbd5e1'
                        : ev.event_type === 'FLASH'
                          ? '#fde047'
                          : '#fb923c';
                return <circle key={i} cx={ev.radar_x} cy={ev.radar_y} r="1.2" fill={fill} fillOpacity="0.65" />;
              })}

            {mode === 'ai' &&
              scenario?.players.map((actor) => {
                const pos = interpolateKeyframes(actor.keyframes, currentTime);
                const dotColor = actor.role === 'YOU' ? '#22d3ee' : actor.role === 'TEAMMATE' ? '#38bdf8' : '#f43f5e';
                const rad = (pos.yaw * Math.PI) / 180;
                const lookX = pos.x + Math.cos(rad) * 3.2;
                const lookY = pos.y + Math.sin(rad) * 3.2;

                return (
                  <g key={actor.id}>
                    <line x1={pos.x} y1={pos.y} x2={lookX} y2={lookY} stroke={dotColor} strokeWidth="0.45" strokeOpacity="0.85" />
                    <circle
                      cx={pos.x}
                      cy={pos.y}
                      r={actor.role === 'YOU' ? '2.1' : '1.7'}
                      fill={dotColor}
                      stroke="#ffffff"
                      strokeWidth={actor.role === 'YOU' ? '0.55' : '0.35'}
                    />
                    <text x={pos.x} y={pos.y - 2.6} textAnchor="middle" fontSize="2.2" fill="#f8fafc" fontWeight="bold">
                      {actor.label}
                    </text>
                  </g>
                );
              })}

            {mode === 'real' &&
              realPlayersAtTime.map((p) => {
                const dotColor = p.isYou ? '#22d3ee' : p.side === 'CT' ? '#38bdf8' : '#f59e0b';
                return (
                  <g key={p.name} opacity={p.isAlive ? 1 : 0.35}>
                    <circle
                      cx={p.x}
                      cy={p.y}
                      r={p.isYou ? '2.1' : '1.5'}
                      fill={dotColor}
                      stroke={p.isYou ? '#ffffff' : '#0f172a'}
                      strokeWidth={p.isYou ? '0.55' : '0.3'}
                    />
                    {p.isYou && (
                      <text x={p.x} y={p.y - 2.6} textAnchor="middle" fontSize="2.2" fill="#22d3ee" fontWeight="bold">
                        {p.name}
                      </text>
                    )}
                  </g>
                );
              })}
          </svg>
        )}
      </div>

      {/* Playback Controls */}
      <div className="rounded-xl bg-[#090d16] border border-slate-800 p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                if (!playing && currentTime >= maxDuration - 0.05) {
                  setCurrentTime(0);
                }
                setPlaying((p) => !p);
              }}
              className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-bold text-white flex items-center gap-1.5"
            >
              {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              <span>{playing ? 'Pausa' : currentTime >= maxDuration - 0.05 ? 'Ver Novamente' : 'Play'}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setCurrentTime(0);
                setPlaying(true);
              }}
              className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
              title="Reiniciar"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
            <span className="text-xs font-mono text-slate-300 ml-1">
              {currentTime.toFixed(1)}s / {maxDuration.toFixed(1)}s
            </span>
          </div>

          <div className="flex items-center gap-1 text-[11px]">
            <button
              type="button"
              onClick={() => setLoop((l) => !l)}
              className={`px-2 py-0.5 rounded font-semibold border mr-1 ${
                loop
                  ? 'bg-emerald-600/30 text-emerald-300 border-emerald-500/50'
                  : 'bg-slate-900 text-slate-400 border-slate-700'
              }`}
            >
              Loop
            </button>
            {[0.5, 1, 2].map((spd) => (
              <button
                key={spd}
                type="button"
                onClick={() => setSpeed(spd)}
                className={`px-2 py-0.5 rounded font-mono border ${
                  speed === spd ? 'bg-sky-600 text-white border-sky-500' : 'bg-slate-900 text-slate-400 border-slate-700'
                }`}
              >
                {spd}x
              </button>
            ))}
          </div>
        </div>

        <input
          type="range"
          min={0}
          max={maxDuration}
          step={0.1}
          value={currentTime}
          onChange={(e) => {
            setPlaying(false);
            setCurrentTime(Number(e.target.value));
          }}
          className="w-full accent-sky-500"
        />

        {activeCaption && (
          <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 px-3 py-2 text-xs text-emerald-100 space-y-0.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
              O que foi corrigido agora ({currentTime.toFixed(1)}s)
            </div>
            <div>{activeCaption}</div>
          </div>
        )}

        {currentTime >= maxDuration - 0.05 && (
          <div className="rounded-lg bg-sky-500/15 border border-sky-500/40 px-3 py-2 flex items-center justify-between gap-2 text-xs">
            <div>
              <span className="font-bold text-sky-300 mr-1.5">Resultado Final:</span>
              <span className="text-slate-100">
                {mode === 'real'
                  ? `Fim do replay real da Ronda ${roundNum} (${maxDuration.toFixed(1)}s).`
                  : scenario?.outcome_pt || scenario?.summary_pt}
              </span>
            </div>
            <button
              type="button"
              onClick={() => {
                setCurrentTime(0);
                setPlaying(true);
              }}
              className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white text-[11px] font-bold shrink-0"
            >
              ↻ Ver Novamente
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
