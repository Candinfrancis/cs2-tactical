import { FormEvent, useState } from 'react';
import { Coins, Crosshair, Radio, Search, Send, TrendingUp, Wifi, WifiOff } from 'lucide-react';
import type { GsiState, MapSummary, SideType } from '../types';
import type { WsStatus } from '../hooks/useCopilotSocket';

export type ActiveView = 'nades' | 'economy' | 'coach';

interface TopBarProps {
  maps: MapSummary[];
  selectedMap: string;
  onSelectMap: (slug: string) => void;
  activeView: ActiveView;
  onChangeView: (view: ActiveView) => void;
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
    <header className="border-b border-slate-800/90 bg-[#0b0e15]/95 backdrop-blur-md sticky top-0 z-30">
      <div className="max-w-[1920px] mx-auto px-4 py-2.5 flex flex-wrap items-center gap-3 justify-between">
        {/* Brand + Primary Navigation */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-400 to-orange-500 flex items-center justify-center text-slate-950 shadow-lg shadow-amber-500/20">
              <Crosshair className="w-5 h-5 stroke-[2.5]" />
            </div>
            <div className="leading-none">
              <h1 className="text-sm font-black tracking-wider uppercase text-white">
                CS2 Copilot
              </h1>
              <span className="text-[10px] font-mono text-slate-400">
                2ND MONITOR · EXTERNAL
              </span>
            </div>
          </div>

          <div className="h-6 w-px bg-slate-800 hidden sm:block" />

          {/* Clean 3-Tab Navigation */}
          <nav className="flex items-center gap-1 bg-[#07090e] p-1 rounded-lg border border-slate-800">
            <button
              type="button"
              onClick={() => onChangeView('nades')}
              className={`px-3 py-1.5 rounded-md text-xs font-bold flex items-center gap-1.5 transition ${
                activeView === 'nades'
                  ? 'bg-amber-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
              <span>Nades & Radar</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeView('economy')}
              className={`px-3 py-1.5 rounded-md text-xs font-bold flex items-center gap-1.5 transition ${
                activeView === 'economy'
                  ? 'bg-emerald-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <Coins className="w-3.5 h-3.5" />
              <span>Economia</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeView('coach')}
              className={`px-3 py-1.5 rounded-md text-xs font-bold flex items-center gap-1.5 transition ${
                activeView === 'coach'
                  ? 'bg-sky-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <TrendingUp className="w-3.5 h-3.5" />
              <span>Pós-Jogo</span>
            </button>
          </nav>
        </div>

        {/* Quick Command Bar */}
        <form onSubmit={handleSubmit} className="flex-1 min-w-[240px] max-w-md">
          <div className="relative flex items-center">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 pointer-events-none" />
            <input
              type="text"
              value={cmdText}
              onChange={(e) => setCmdText(e.target.value)}
              placeholder='Ex: "smoke janela mirage", "onde é firebox"...'
              className="w-full bg-[#07090e] border border-slate-800 focus:border-amber-400/70 focus:outline-none rounded-lg pl-9 pr-16 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 transition"
            />
            <button
              type="submit"
              disabled={sending || !cmdText.trim()}
              className="absolute right-1.5 px-2.5 py-1 rounded-md bg-amber-400 hover:bg-amber-300 disabled:opacity-35 text-slate-950 font-bold text-[11px] flex items-center gap-1 transition"
            >
              <Send className="w-3 h-3" />
              <span>IR</span>
            </button>
          </div>
          {commandFeedback && (
            <p className="text-[10px] text-amber-300/90 mt-0.5 truncate font-mono">
              &gt; {commandFeedback}
            </p>
          )}
        </form>

        {/* Right: Side Toggle + Live Telemetry Badges */}
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-0.5 bg-[#07090e] p-1 rounded-lg border border-slate-800">
            <button
              type="button"
              onClick={() => onToggleSide('TR')}
              className={`px-3 py-1 rounded-md text-xs font-black tracking-wider transition ${
                activeSide === 'TR'
                  ? 'bg-amber-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-amber-300'
              }`}
            >
              T
            </button>
            <button
              type="button"
              onClick={() => onToggleSide('CT')}
              className={`px-3 py-1 rounded-md text-xs font-black tracking-wider transition ${
                activeSide === 'CT'
                  ? 'bg-sky-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-sky-300'
              }`}
            >
              CT
            </button>
          </div>

          {gsiState?.active && (
            <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-mono bg-sky-500/15 text-sky-300 border border-sky-500/35">
              <Radio className="w-3 h-3 animate-pulse" />
              <span>
                {gsiState.map_slug?.toUpperCase()} {gsiState.score_ct}-{gsiState.score_t}
              </span>
            </div>
          )}

          <div
            className={`flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-mono border ${
              wsStatus === 'connected'
                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
            }`}
            title="WebSocket em tempo real"
          >
            {wsStatus === 'connected' ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            <span className="hidden sm:inline">{wsStatus === 'connected' ? 'LIVE' : 'OFF'}</span>
          </div>
        </div>
      </div>

      {/* Sleek Map Selector Bar */}
      <div className="border-t border-slate-800/70 bg-[#07090e]/90">
        <div className="max-w-[1920px] mx-auto px-4 py-1.5 flex items-center gap-1.5 overflow-x-auto">
          {maps.map((m) => {
            const isActive = m.slug === selectedMap;
            const hasData = m.lineups_count > 0;
            return (
              <button
                key={m.slug}
                type="button"
                onClick={() => onSelectMap(m.slug)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-bold tracking-wide flex items-center gap-2 whitespace-nowrap transition border ${
                  isActive
                    ? 'bg-white text-slate-950 border-white shadow-md'
                    : hasData
                      ? 'bg-[#111622] text-slate-200 border-slate-800 hover:border-slate-600 hover:bg-[#171e2e]'
                      : 'bg-transparent text-slate-500 border-slate-800/50 hover:text-slate-300'
                }`}
              >
                <span>{m.name}</span>
                {m.lineups_count > 0 && (
                  <span
                    className={`text-[10px] font-mono px-1.5 py-0.5 rounded-full ${
                      isActive ? 'bg-slate-900/15 text-slate-900 font-bold' : 'bg-slate-800/90 text-amber-300'
                    }`}
                  >
                    {m.lineups_count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </header>
  );
}
