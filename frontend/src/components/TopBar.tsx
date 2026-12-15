import { useEffect, useState } from 'react';
import { BarChart3, Bot, Cpu, FileArchive, Trophy, Wifi, WifiOff } from 'lucide-react';
import { api } from '../api';
import type { WsStatus } from '../hooks/useCopilotSocket';

export type ActiveView = 'dashboard' | 'my-demos' | 'pro-library' | 'coach';

interface TopBarProps {
  activeView: ActiveView;
  onChangeView: (view: ActiveView) => void;
  wsStatus: WsStatus;
  playerName: string;
  onPlayerNameChange: (name: string) => void;
}

const NAV_TABS: Array<{ id: ActiveView; label: string; icon: typeof BarChart3; activeClass: string }> = [
  { id: 'dashboard', label: 'Dashboard', icon: BarChart3, activeClass: 'bg-white text-slate-950 shadow' },
  { id: 'my-demos', label: 'Minhas Demos', icon: FileArchive, activeClass: 'bg-sky-400 text-slate-950 shadow' },
  { id: 'pro-library', label: 'Biblioteca Pro', icon: Trophy, activeClass: 'bg-orange-400 text-slate-950 shadow' },
  { id: 'coach', label: 'Coach IA', icon: Bot, activeClass: 'bg-violet-400 text-slate-950 shadow' },
];

export function TopBar({
  activeView,
  onChangeView,
  wsStatus,
  playerName,
  onPlayerNameChange,
}: TopBarProps) {
  const [models, setModels] = useState<Array<{ id: string; display_name: string }>>([]);
  const [activeModel, setActiveModel] = useState<string>('');

  useEffect(() => {
    api
      .getAiModels()
      .then((res) => {
        setModels(res.models);
        setActiveModel(res.active_model);
      })
      .catch(() => {});
  }, []);

  const handleModelChange = async (nextModel: string) => {
    setActiveModel(nextModel);
    try {
      await api.setAiModel(nextModel);
    } catch {
      // ignore transient errors
    }
  };

  return (
    <header className="border-b border-slate-800/90 bg-[#0b0e15]/95 backdrop-blur-md sticky top-0 z-30">
      <div className="max-w-[1920px] mx-auto px-4 py-2.5 flex flex-wrap items-center gap-3 justify-between">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-sky-500 flex items-center justify-center text-white font-black text-sm shadow-lg shadow-violet-500/20">
            AI
          </div>
          <div className="leading-none">
            <h1 className="text-sm font-black tracking-wider uppercase text-white">
              CS2 Demo Coach AI
            </h1>
            <span className="text-[10px] font-mono text-slate-400">
              PERSONAL ANALYTICS · PRO BENCHMARK · OFFLINE-FIRST
            </span>
          </div>
        </div>

        {/* 4 Clean Navigation Tabs */}
        <nav className="flex items-center gap-1 bg-[#07090e] p-1 rounded-xl border border-slate-800 flex-wrap">
          {NAV_TABS.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeView === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onChangeView(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition ${
                  isActive ? tab.activeClass : 'text-slate-400 hover:text-white'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Right: AI Model Selector + Player CS2 Name + WebSocket Status */}
        <div className="flex items-center gap-2">
          {models.length > 0 && (
            <div className="flex items-center gap-1 bg-[#07090e] border border-slate-800 rounded-lg px-2 py-1">
              <Cpu className="w-3.5 h-3.5 text-violet-400 shrink-0" />
              <select
                value={activeModel}
                onChange={(e) => handleModelChange(e.target.value)}
                title="Escolher modelo Gemini acessível pela tua API key"
                className="bg-transparent text-[11px] font-semibold text-slate-200 focus:outline-none max-w-[165px]"
              >
                {models.map((m) => (
                  <option key={m.id} value={m.id} className="bg-[#0b0e15] text-slate-100">
                    {m.display_name}
                  </option>
                ))}
              </select>
            </div>
          )}

          <input
            type="text"
            value={playerName}
            onChange={(e) => onPlayerNameChange(e.target.value)}
            placeholder="Teu Nick CS2..."
            title="Nome usado pelo demoparser2 para filtrar as tuas stats nas demos"
            className="bg-[#07090e] border border-slate-800 focus:border-sky-400 focus:outline-none rounded-lg px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 w-36 sm:w-44"
          />

          <div
            className={`flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[10px] font-mono border ${
              wsStatus === 'connected'
                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
            }`}
            title="WebSocket para estado de jobs em tempo real"
          >
            {wsStatus === 'connected' ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            <span className="hidden sm:inline">{wsStatus === 'connected' ? 'LIVE' : 'OFF'}</span>
          </div>
        </div>
      </div>
    </header>
  );
}
