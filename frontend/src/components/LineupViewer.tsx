import { ArrowRight, Flame, Image as ImageIcon, Search, Sparkles, Wind, X, Zap } from 'lucide-react';
import type { Lineup, SideType, UtilityType } from '../types';

interface LineupViewerProps {
  lineups: Lineup[];
  selectedLineup: Lineup | null;
  onSelectLineup: (lineup: Lineup) => void;
  sideFilter: SideType | 'ALL';
  onSideFilterChange: (side: SideType | 'ALL') => void;
  utilityFilter: UtilityType | 'ALL';
  onUtilityFilterChange: (utility: UtilityType | 'ALL') => void;
  searchQuery: string;
  onSearchQueryChange: (q: string) => void;
}

const THROW_LABELS: Record<Lineup['throw_type'], string> = {
  JUMPTHROW: 'Jumpthrow',
  W_JUMPTHROW: 'W + Jumpthrow',
  LEFT_CLICK: 'Left Click',
  RIGHT_CLICK: 'Right Click',
  LEFT_RIGHT_CLICK: 'L + R Click',
  RUNNING: 'Running',
  WALK_JUMPTHROW: 'Walk + JT',
};

function utilityBadgeStyle(type: UtilityType): string {
  switch (type) {
    case 'SMOKE':
      return 'bg-slate-600/30 text-slate-200 border-slate-500/50';
    case 'MOLOTOV':
      return 'bg-orange-500/20 text-orange-300 border-orange-500/40';
    case 'FLASH':
      return 'bg-yellow-400/20 text-yellow-200 border-yellow-400/40';
    case 'HE':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
  }
}

function UtilityIcon({ type }: { type: UtilityType }) {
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

export function LineupViewer({
  lineups,
  selectedLineup,
  onSelectLineup,
  sideFilter,
  onSideFilterChange,
  utilityFilter,
  onUtilityFilterChange,
  searchQuery,
  onSearchQueryChange,
}: LineupViewerProps) {
  return (
    <section className="bg-hud-panel border border-hud-border rounded-xl flex flex-col overflow-hidden">
      {/* Header + Filters */}
      <div className="px-4 py-3 border-b border-hud-border space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
            Lineups & Utilitários ({lineups.length})
          </h2>

          {/* Side Filter */}
          <div className="flex items-center gap-1 bg-hud-bg p-0.5 rounded-md border border-hud-border text-[11px] font-bold">
            {(['ALL', 'TR', 'CT'] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => onSideFilterChange(s)}
                className={`px-2 py-0.5 rounded transition ${
                  sideFilter === s
                    ? s === 'CT'
                      ? 'bg-sky-500 text-slate-950'
                      : s === 'TR'
                        ? 'bg-amber-500 text-slate-950'
                        : 'bg-slate-200 text-slate-950'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {s === 'ALL' ? 'TODOS' : s}
              </button>
            ))}
          </div>
        </div>

        {/* Utility Filter + Search */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 flex-wrap">
            {(['ALL', 'SMOKE', 'MOLOTOV', 'FLASH', 'HE'] as const).map((u) => (
              <button
                key={u}
                type="button"
                onClick={() => onUtilityFilterChange(u)}
                className={`px-2 py-1 rounded-md text-[11px] font-semibold border transition ${
                  utilityFilter === u
                    ? 'bg-slate-100 text-slate-950 border-slate-100'
                    : 'bg-hud-bg text-slate-400 border-hud-border hover:text-slate-200'
                }`}
              >
                {u === 'ALL' ? 'Todas' : u}
              </button>
            ))}
          </div>

          <div className="relative flex-1 min-w-[160px]">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchQueryChange(e.target.value)}
              placeholder="Filtrar origem, destino..."
              className="w-full bg-hud-bg border border-hud-border focus:border-amber-400/70 focus:outline-none rounded-md pl-8 pr-7 py-1 text-xs text-slate-100 placeholder:text-slate-500"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => onSearchQueryChange('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                title="Limpar filtro"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Focused Lineup Detail */}
      {selectedLineup && (
        <div className="p-4 border-b border-hud-border bg-hud-card/85 space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-1.5 flex-wrap mb-1">
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-bold border ${utilityBadgeStyle(
                    selectedLineup.utility_type
                  )}`}
                >
                  <UtilityIcon type={selectedLineup.utility_type} />
                  {selectedLineup.utility_type}
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                    selectedLineup.side === 'CT'
                      ? 'bg-sky-500/20 text-sky-300'
                      : 'bg-amber-500/20 text-amber-300'
                  }`}
                >
                  {selectedLineup.side}
                </span>
                <span className="px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  {THROW_LABELS[selectedLineup.throw_type]}
                </span>
                <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-800 text-slate-300">
                  {selectedLineup.difficulty}
                </span>
              </div>
              <h3 className="text-base font-extrabold text-white">{selectedLineup.title}</h3>
            </div>

            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-hud-bg border border-hud-border text-xs font-mono">
              <span className="text-slate-300">{selectedLineup.from_callout}</span>
              <ArrowRight className="w-3.5 h-3.5 text-amber-400" />
              <span className="text-amber-300 font-bold">{selectedLineup.to_callout}</span>
            </div>
          </div>

          <p className="text-sm text-slate-100 leading-relaxed bg-hud-bg/70 p-3 rounded-lg border border-hud-border/80">
            {selectedLineup.instructions_pt}
          </p>

          {/* 3-Panel Reference Slots (Position, Aim, Result) */}
          <div className="grid grid-cols-3 gap-2">
            {[
              { label: '1. Posição', url: selectedLineup.position_image_url },
              { label: '2. Mira', url: selectedLineup.aim_image_url },
              { label: '3. Resultado', url: selectedLineup.result_image_url },
            ].map((slot) => (
              <div
                key={slot.label}
                className="rounded-lg border border-hud-border bg-hud-bg overflow-hidden flex flex-col"
              >
                <div className="px-2 py-1 text-[10px] font-mono font-bold uppercase text-slate-400 border-b border-hud-border/70">
                  {slot.label}
                </div>
                {slot.url ? (
                  <img
                    src={slot.url}
                    alt={`${selectedLineup.title} - ${slot.label}`}
                    className="w-full h-24 object-cover"
                  />
                ) : (
                  <div className="h-24 flex flex-col items-center justify-center text-slate-600 px-2 text-center">
                    <ImageIcon className="w-5 h-5 mb-1 opacity-60" />
                    <span className="text-[10px]">Print via IA (Fase 3)</span>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Lineups List */}
      <div className="divide-y divide-hud-border/60 max-h-[340px] overflow-y-auto">
        {lineups.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-400">
            Nenhuma lineup encontrada com os filtros atuais.
          </div>
        ) : (
          lineups.map((lu) => {
            const isSelected = selectedLineup?.id === lu.id;
            return (
              <button
                key={lu.id}
                type="button"
                onClick={() => onSelectLineup(lu)}
                className={`w-full text-left px-4 py-2.5 flex items-center justify-between gap-3 transition ${
                  isSelected
                    ? 'bg-amber-500/10 border-l-2 border-l-amber-400'
                    : 'hover:bg-hud-card/60'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${utilityBadgeStyle(
                        lu.utility_type
                      )}`}
                    >
                      {lu.utility_type}
                    </span>
                    <span
                      className={`text-[10px] font-bold ${
                        lu.side === 'CT' ? 'text-sky-400' : 'text-amber-400'
                      }`}
                    >
                      {lu.side}
                    </span>
                    <span className="text-xs font-semibold text-slate-100 truncate">
                      {lu.title}
                    </span>
                  </div>
                  <p className="text-[11px] font-mono text-slate-400 mt-0.5">
                    {lu.from_callout} → {lu.to_callout} · {THROW_LABELS[lu.throw_type]}
                  </p>
                </div>
              </button>
            );
          })
        )}
      </div>
    </section>
  );
}
