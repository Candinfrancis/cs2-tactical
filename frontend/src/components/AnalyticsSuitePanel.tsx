import { FormEvent, useEffect, useState } from 'react';
import { BarChart3, Bot, Shield, Swords } from 'lucide-react';
import { api } from '../api';
import type { SideType } from '../types';

interface AnalyticsSuitePanelProps {
  selectedMap: string;
  activeSide: SideType;
}

type SuiteTab = 'dashboard' | 'tactical' | 'faceit' | 'coaching';

export function AnalyticsSuitePanel({ selectedMap, activeSide }: AnalyticsSuitePanelProps) {
  const [tab, setTab] = useState<SuiteTab>('dashboard');
  const [playerFilter, setPlayerFilter] = useState('');
  const [dashboard, setDashboard] = useState<Record<string, unknown> | null>(null);

  // Tactical state
  const [setups, setSetups] = useState<
    Array<{ id: number; map_slug: string; side: SideType; name: string; roles: Array<{ role: string; position: string; utility: string }> }>
  >([]);
  const [newSetupName, setNewSetupName] = useState('');
  const [routes, setRoutes] = useState<Array<{ name: string; timing_sec: number; priority: string; waypoints: string[] }>>([]);
  const [teamEco, setTeamEco] = useState<{ recommendation: string; avg_money: number; next_loss_bonus: number } | null>(null);
  const [balancesInput, setBalancesInput] = useState('4700, 4200, 3900, 4500, 5100');

  // FACEIT state
  const [faceitNick, setFaceitNick] = useState('XGundiX');
  const [faceitProfile, setFaceitProfile] = useState<{
    nickname: string;
    skill_level: number;
    faceit_elo: number;
    region: string;
    source: string;
    error?: string;
  } | null>(null);
  const [veto, setVeto] = useState<{
    recommended_picks: Array<{ map: string; edge: number }>;
    recommended_bans: Array<{ map: string; edge: number }>;
  } | null>(null);

  // Coaching state
  const [chatQuestion, setChatQuestion] = useState('');
  const [chatAnswer, setChatAnswer] = useState<string | null>(null);
  const [trainingPlan, setTrainingPlan] = useState<
    Array<{ day: number; warmup: string; main_focus: string; demo_review: string }>
  >([]);

  useEffect(() => {
    api.getAnalyticsDashboard(playerFilter || undefined, selectedMap).then(setDashboard).catch(() => setDashboard(null));
    api.getTacticalSetups(selectedMap, activeSide).then(setSetups).catch(() => setSetups([]));
    api.getTacticalRoutes(selectedMap, activeSide).then((r) => setRoutes(r.routes)).catch(() => setRoutes([]));
  }, [selectedMap, activeSide, playerFilter]);

  const handleCreateSetup = async (e: FormEvent) => {
    e.preventDefault();
    if (!newSetupName.trim()) return;
    const created = await api.createTacticalSetup({
      map_slug: selectedMap,
      side: activeSide,
      name: newSetupName.trim(),
      roles: [
        { role: 'Entry', position: 'Main', utility: 'Flash' },
        { role: 'Support', position: 'Mid', utility: 'Smoke' },
      ],
    });
    setSetups((prev) => [created, ...prev]);
    setNewSetupName('');
  };

  const handleSimTeamEco = async () => {
    const nums = balancesInput
      .split(',')
      .map((x) => parseInt(x.trim(), 10))
      .filter((n) => !Number.isNaN(n));
    const res = await api.simulateTeamEconomy(nums.length ? nums : [4000, 4000, 4000, 4000, 4000], activeSide, 1);
    setTeamEco(res);
  };

  const handleFaceitLookup = async () => {
    if (!faceitNick.trim()) return;
    const [prof, vetoRes] = await Promise.all([
      api.getFaceitPlayer(faceitNick.trim()),
      api.recommendFaceitVeto(
        { mirage: 64, inferno: 58, ancient: 52, nuke: 42, dust2: 55, anubis: 48, vertigo: 40 },
        { mirage: 45, inferno: 60, ancient: 44, nuke: 68, dust2: 50, anubis: 52, vertigo: 59 }
      ),
    ]);
    setFaceitProfile(prof);
    setVeto(vetoRes);
  };

  const handleAskCoach = async (e: FormEvent) => {
    e.preventDefault();
    if (!chatQuestion.trim()) return;
    const [chatRes, planRes] = await Promise.all([
      api.askDemoChat(chatQuestion.trim(), playerFilter || undefined),
      api.getTrainingPlan(1.08, 78, 46, 5),
    ]);
    setChatAnswer(chatRes.answer);
    setTrainingPlan(planRes.schedule);
  };

  const history = (dashboard?.history as { matches_count?: number; win_rate_pct?: number; avg_kd?: number; avg_adr?: number } | undefined) ?? {};

  return (
    <div className="max-w-[1920px] mx-auto p-4 space-y-4">
      {/* Sub-navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-hud-panel border border-hud-border rounded-xl p-3">
        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ['dashboard', 'Analytics Dashboard', BarChart3],
              ['tactical', 'Tactical & Economy', Swords],
              ['faceit', 'FACEIT Intel', Shield],
              ['coaching', 'AI Coaching', Bot],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition ${
                tab === id
                  ? 'bg-amber-500 text-slate-950 shadow'
                  : 'bg-hud-bg text-slate-300 border border-hud-border hover:border-slate-500'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        <input
          type="text"
          value={playerFilter}
          onChange={(e) => setPlayerFilter(e.target.value)}
          placeholder="Filtrar jogador (ex: XGundiX)..."
          className="bg-hud-bg border border-hud-border rounded-lg px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 w-56"
        />
      </div>

      {tab === 'dashboard' && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            ['Partidas', String(history.matches_count ?? 0)],
            ['Win Rate', `${history.win_rate_pct ?? 0}%`],
            ['K/D Médio', String(history.avg_kd ?? 0)],
            ['ADR Médio', String(history.avg_adr ?? 0)],
          ].map(([label, val]) => (
            <div key={label} className="bg-hud-panel border border-hud-border rounded-xl p-4">
              <p className="text-[11px] uppercase tracking-wider text-slate-400">{label}</p>
              <p className="text-2xl font-bold font-mono text-amber-400 mt-1">{val}</p>
            </div>
          ))}
        </div>
      )}

      {tab === 'tactical' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-hud-panel border border-hud-border rounded-xl p-4 space-y-3">
            <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider">
              Tactical Setup Builder ({selectedMap.toUpperCase()} · {activeSide})
            </h2>
            <form onSubmit={handleCreateSetup} className="flex gap-2">
              <input
                type="text"
                value={newSetupName}
                onChange={(e) => setNewSetupName(e.target.value)}
                placeholder="Nome do setup (ex: B Split Fast)"
                className="flex-1 bg-hud-bg border border-hud-border rounded-lg px-3 py-1.5 text-xs text-slate-100"
              />
              <button
                type="submit"
                className="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-xs"
              >
                Guardar SQLite
              </button>
            </form>
            <div className="space-y-2">
              {setups.map((s) => (
                <div key={s.id} className="bg-hud-bg border border-hud-border rounded-lg p-2.5 text-xs">
                  <div className="font-bold text-slate-100">{s.name}</div>
                  <div className="text-slate-400 mt-1">
                    {s.roles.map((r) => `${r.role}: ${r.position} (${r.utility})`).join(' · ')}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-hud-panel border border-hud-border rounded-xl p-4 space-y-3">
            <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider">
              Team Economy Simulator & Rotas
            </h2>
            <div className="flex gap-2">
              <input
                type="text"
                value={balancesInput}
                onChange={(e) => setBalancesInput(e.target.value)}
                className="flex-1 bg-hud-bg border border-hud-border rounded-lg px-3 py-1.5 text-xs font-mono text-slate-100"
              />
              <button
                type="button"
                onClick={handleSimTeamEco}
                className="px-3 py-1.5 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-xs"
              >
                Simular
              </button>
            </div>
            {teamEco && (
              <div className="bg-hud-bg border border-sky-500/40 rounded-lg p-3 text-xs font-mono text-sky-300">
                CALL: <strong>{teamEco.recommendation}</strong> · Média ${teamEco.avg_money} · Próximo Loss Bonus ${teamEco.next_loss_bonus}
              </div>
            )}
            <div className="space-y-1.5">
              {routes.map((rt) => (
                <div key={rt.name} className="bg-hud-bg border border-hud-border rounded-lg px-3 py-2 text-xs flex justify-between">
                  <span className="text-slate-200 font-semibold">{rt.name}</span>
                  <span className="font-mono text-amber-400">{rt.timing_sec}s · {rt.waypoints.join(' → ')}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'faceit' && (
        <div className="bg-hud-panel border border-hud-border rounded-xl p-4 space-y-3">
          <div className="flex gap-2 max-w-md">
            <input
              type="text"
              value={faceitNick}
              onChange={(e) => setFaceitNick(e.target.value)}
              placeholder="FACEIT Nickname"
              className="flex-1 bg-hud-bg border border-hud-border rounded-lg px-3 py-1.5 text-xs text-slate-100"
            />
            <button
              type="button"
              onClick={handleFaceitLookup}
              className="px-3 py-1.5 rounded-lg bg-orange-500 hover:bg-orange-400 text-slate-950 font-bold text-xs"
            >
              Consultar FACEIT
            </button>
          </div>
          {faceitProfile && (
            <div className="bg-hud-bg border border-hud-border rounded-lg p-3 text-xs font-mono text-slate-200">
              {faceitProfile.nickname} · Level {faceitProfile.skill_level} · {faceitProfile.faceit_elo} ELO ({faceitProfile.region}) · Fonte: {faceitProfile.source}
            </div>
          )}
          {veto && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="bg-hud-bg border border-emerald-500/30 rounded-lg p-3">
                <p className="font-bold text-emerald-400 mb-1">Picks Recomendados</p>
                {veto.recommended_picks.map((p) => (
                  <div key={p.map} className="text-slate-200">{p.map.toUpperCase()} (edge +{p.edge}%)</div>
                ))}
              </div>
              <div className="bg-hud-bg border border-rose-500/30 rounded-lg p-3">
                <p className="font-bold text-rose-400 mb-1">Bans Recomendados</p>
                {veto.recommended_bans.map((b) => (
                  <div key={b.map} className="text-slate-200">{b.map.toUpperCase()} (edge {b.edge}%)</div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'coaching' && (
        <div className="bg-hud-panel border border-hud-border rounded-xl p-4 space-y-3">
          <form onSubmit={handleAskCoach} className="flex gap-2">
            <input
              type="text"
              value={chatQuestion}
              onChange={(e) => setChatQuestion(e.target.value)}
              placeholder='Pergunta ao AI Coach (ex: "Qual é o meu ADR médio?")'
              className="flex-1 bg-hud-bg border border-hud-border rounded-lg px-3 py-1.5 text-xs text-slate-100"
            />
            <button
              type="submit"
              className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs"
            >
              Perguntar
            </button>
          </form>
          {chatAnswer && (
            <div className="bg-hud-bg border border-emerald-500/40 rounded-lg p-3 text-xs text-emerald-300 font-mono">
              {chatAnswer}
            </div>
          )}
          {trainingPlan.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
              {trainingPlan.map((d) => (
                <div key={d.day} className="bg-hud-bg border border-hud-border rounded-lg p-2.5 text-xs">
                  <p className="font-bold text-amber-400">Dia {d.day}</p>
                  <p className="text-slate-200 mt-1">{d.main_focus}</p>
                  <p className="text-slate-400 mt-1">{d.warmup}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
