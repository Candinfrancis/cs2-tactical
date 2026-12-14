import { FormEvent, useState } from 'react';
import { Crosshair, Radio, Search, Send, TrendingUp, Wifi, WifiOff } from 'lucide-react';
import type { GsiState, MapSummary, SideType } from '../types';
import type { WsStatus } from '../hooks/useCopilotSocket';

interface TopBarProps {
  maps: MapSummary[];
  selectedMap: string;
  onSelectMap: (slug: string) => void;
  activeView: 'hud' | 'coach' | 'suite';
  onChangeView: (view: 'hud' | 'coach' | 'suite') => void;
  activeSide: SideType;
  onToggleSide: (side: SideType) => void;
  wsStatus: WsStatus;
  gsiState: GsiState | null;
  commandFeedback: string | null;
  onSendCommand: (text: string) => Promise<void>;
}

export function TopBar({
  maps,
  selectedMap,
  onSelectMap,
  activeView,
  onChangeView,
  activeSide,
  onToggleSide,
  wsStatus,
  gsiState,
  commandFeedback,
  onSendCommand,
}: TopBarProps) {
  const [cmdText, setCmdText] = useState('');
  const [sending, setSending] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = cmdText.trim();
    if (!trimmed || sending) return;
    setSending(true);
    try {
      await onSendCommand(trimmed);
      setCmdText('');
    } finally {
      setSending(false);
    }
  };

  return (
    <header className="border-b border-hud-border bg-hud-panel/95 backdrop-blur sticky top-0 z-30">
      <div className="max-w-[1920px] mx-auto px-4 py-2.5 flex flex-wrap items-center gap-3 justify-between">
        {/* Brand + Status */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-amber-500/15 border border-amber-500/40 flex items-center justify-center text-amber-400">
              <Crosshair className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-wider uppercase text-slate-100 leading-none">
                CS2 Tactical Copilot
              </h1>
              <p className="text-[11px] text-slate-400 mt-0.5">
                2nd Monitor HUD · FACEIT Safe
              </p>
            </div>
          </div>

          <div className="h-6 w-px bg-hud-border hidden sm:block" />

          {/* WS Status */}
          <div
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono border ${
              wsStatus === 'connected'
                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
            }`}
            title="WebSocket em tempo real"
          >
            {wsStatus === 'connected' ? (
              <Wifi className="w-3.5 h-3.5" />
            ) : (
              <WifiOff className="w-3.5 h-3.5" />
            )}
            <span>{wsStatus === 'connected' ? 'WS LIVE' : 'WS OFF'}</span>
          </div>

          {/* GSI Status */}
          {gsiState?.active ? (
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono bg-sky-500/15 text-sky-300 border border-sky-500/40">
              <Radio className="w-3.5 h-3.5 animate-pulse" />
              <span>
                GSI {gsiState.map_slug?.toUpperCase()} · {gsiState.score_ct}-{gsiState.score_t}
                {gsiState.round_phase ? ` · ${gsiState.round_phase.toUpperCase()}` : ''}
              </span>
            </div>
          ) : (
            <div
              className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono bg-slate-800/70 text-slate-400 border border-slate-700/60"
              title="Aguardando webhook oficial CS2 GSI em /api/gsi"
            >
              <Radio className="w-3.5 h-3.5" />
              <span>GSI STANDBY</span>
            </div>
          )}
        </div>

        {/* Quick Command Input (PT/EN) */}
        <form onSubmit={handleSubmit} className="flex-1 min-w-[280px] max-w-xl">
          <div className="relative flex items-center">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 pointer-events-none" />
            <input
              type="text"
              value={cmdText}
              onChange={(e) => setCmdText(e.target.value)}
              placeholder='Comando rápido PT/EN: "smoke janela mirage", "onde é firebox"...'
              className="w-full bg-hud-bg border border-hud-border focus:border-amber-400/70 focus:outline-none rounded-lg pl-9 pr-20 py-1.5 text-sm text-slate-100 placeholder:text-slate-500"
            />
            <button
              type="submit"
              disabled={sending || !cmdText.trim()}
              className="absolute right-1.5 px-2.5 py-1 rounded-md bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 font-semibold text-xs flex items-center gap-1 transition"
            >
              <Send className="w-3 h-3" />
              <span>IR</span>
            </button>
          </div>
          {commandFeedback && (
            <p className="text-[11px] text-amber-300 mt-1 truncate font-mono">
              &gt; {commandFeedback}
            </p>
          )}
        </form>

        {/* View Switcher (HUD em Jogo vs Análise Pós-Jogo) + Active Side Toggle */}
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 bg-hud-bg p-1 rounded-lg border border-hud-border">
            <button
              type="button"
              onClick={() => onChangeView('hud')}
              className={`px-2.5 py-1 rounded-md text-xs font-bold transition ${
                activeView === 'hud'
                  ? 'bg-slate-100 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              HUD Jogo
            </button>
            <button
              type="button"
              onClick={() => onChangeView('coach')}
              className={`px-2.5 py-1 rounded-md text-xs font-bold flex items-center gap-1 transition ${
                activeView === 'coach'
                  ? 'bg-orange-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-orange-300'
              }`}
            >
              <TrendingUp className="w-3.5 h-3.5" />
              <span>Pós-Jogo</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeView('suite')}
              className={`px-2.5 py-1 rounded-md text-xs font-bold transition ${
                activeView === 'suite'
                  ? 'bg-amber-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-amber-300'
              }`}
            >
              Pro Suite
            </button>
          </div>

          <div className="flex items-center gap-1 bg-hud-bg p-1 rounded-lg border border-hud-border">
            <button
              type="button"
              onClick={() => onToggleSide('CT')}
              className={`px-3 py-1 rounded-md text-xs font-bold tracking-wider transition ${
                activeSide === 'CT'
                  ? 'bg-sky-500 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-sky-300'
              }`}
            >
              CT
            </button>
            <button
              type="button"
              onClick={() => onToggleSide('TR')}
              className={`px-3 py-1 rounded-md text-xs font-bold tracking-wider transition ${
                activeSide === 'TR'
                  ? 'bg-amber-500 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-amber-300'
              }`}
            >
              TR
            </button>
          </div>
        </div>
      </div>

      {/* Map Selector Tabs */}
      <div className="border-t border-hud-border/70 bg-hud-bg/60">
        <div className="max-w-[1920px] mx-auto px-4 py-1.5 flex items-center gap-1.5 overflow-x-auto">
          {maps.map((m) => {
            const isActive = m.slug === selectedMap;
            const hasData = m.callouts_count > 0 || m.lineups_count > 0;
            return (
              <button
                key={m.slug}
                type="button"
                onClick={() => onSelectMap(m.slug)}
                title={m.tactical_focus ? `${m.tactical_focus} — ${m.meta_note ?? ''}` : m.name}
                className={`px-3 py-1.5 rounded-md text-xs font-semibold tracking-wide flex items-center gap-2 whitespace-nowrap transition border ${
                  isActive
                    ? 'bg-slate-100 text-slate-950 border-slate-100 shadow-sm'
                    : hasData
                      ? 'bg-hud-card text-slate-200 border-hud-border hover:border-slate-500'
                      : 'bg-hud-panel/50 text-slate-500 border-hud-border/50 hover:text-slate-300'
                }`}
              >
                <span>{m.name}</span>
                {!m.active_duty && (
                  <span className="text-[9px] font-mono uppercase px-1 py-0.5 rounded bg-amber-500/20 text-amber-300">
                    Classic
                  </span>
                )}
                <span
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                    isActive
                      ? 'bg-slate-900/15 text-slate-900'
                      : hasData
                        ? 'bg-slate-800 text-slate-400'
                        : 'bg-slate-900/60 text-slate-600'
                  }`}
                >
                  {m.callouts_count}C · {m.lineups_count}L
                </span>
              </button>
            );
          })}
        </div>
        {(() => {
          const active = maps.find((m) => m.slug === selectedMap);
          if (!active?.tactical_focus && !active?.meta_note) return null;
          return (
            <div className="max-w-[1920px] mx-auto px-4 pb-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              <span className="font-semibold text-amber-300">{active.name}:</span>
              {active.tactical_focus && <span className="text-slate-200">{active.tactical_focus}</span>}
              {active.meta_note && <span className="text-slate-400">· {active.meta_note}</span>}
            </div>
          );
        })()}
      </div>
    </header>
  );
}
