import { DragEvent, FormEvent, useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Flame,
  Maximize2,
  Plus,
  Search,
  Sparkles,
  Star,
  Upload,
  Wind,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../api';
import type { Callout, DifficultyType, Lineup, SideType, ThrowType, UtilityType } from '../types';

type ImageSlot = 'position' | 'aim' | 'result';

interface LineupViewerProps {
  mapSlug: string;
  callouts: Callout[];
  lineups: Lineup[];
  allDestinations: string[];
  selectedDestination: string;
  onSelectDestination: (dest: string) => void;
  allOrigins: string[];
  selectedOrigin: string;
  onSelectOrigin: (origin: string) => void;
  selectedLineup: Lineup | null;
  onSelectLineup: (lineup: Lineup) => void;
  onLineupUpdated: (updated: Lineup) => void;
  onLineupCreated: (created: Lineup) => void;
  favoriteIds: Set<number>;
  onToggleFavorite: (lineupId: number) => void;
  searchQuery: string;
  onSearchQueryChange: (q: string) => void;
}

interface ThrowMeta {
  label: string;
  mouseLabel: string;
  left: boolean;
  right: boolean;
}

const THROW_META: Record<ThrowType, ThrowMeta> = {
  JUMPTHROW: { label: 'LMB + JUMPTHROW', mouseLabel: 'Botão Esq. + Jump', left: true, right: false },
  W_JUMPTHROW: { label: 'W + LMB + JUMP', mouseLabel: 'W + Botão Esq. + Jump', left: true, right: false },
  LEFT_CLICK: { label: 'LMB (BOTÃO ESQ.)', mouseLabel: 'Botão Esquerdo', left: true, right: false },
  RIGHT_CLICK: { label: 'RMB (BOTÃO DIR.)', mouseLabel: 'Botão Direito', left: false, right: true },
  LEFT_RIGHT_CLICK: { label: 'LMB + RMB (2 BOTÕES)', mouseLabel: 'Esquerdo + Direito', left: true, right: true },
  RUNNING: { label: 'CORRER + LMB', mouseLabel: 'Correr + Botão Esq.', left: true, right: false },
  WALK_JUMPTHROW: { label: 'ANDAR + LMB + JUMP', mouseLabel: 'Shift + Botão Esq. + Jump', left: true, right: false },
};

const SLOTS: Array<{ slot: ImageSlot; label: string; shortLabel: string }> = [
  { slot: 'position', label: '1. Posição', shortLabel: '1. Posição' },
  { slot: 'aim', label: '2. Mira', shortLabel: '2. Mira' },
  { slot: 'result', label: '3. Resultado', shortLabel: '3. Resultado' },
];

function MouseButtonIcon({ left, right, className = 'w-4 h-4' }: { left: boolean; right: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <rect x="5" y="2" width="14" height="20" rx="7" stroke="currentColor" strokeWidth="2" />
      {left && <path d="M6 9V8.5C6 5.46 8.46 3 11.5 3H12V9H6Z" fill="currentColor" />}
      {right && <path d="M18 9V8.5C18 5.46 15.54 3 12.5 3H12V9H18Z" fill="currentColor" />}
      <line x1="12" y1="2.5" x2="12" y2="10" stroke="currentColor" strokeWidth="1.8" />
      <line x1="5.5" y1="10" x2="18.5" y2="10" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}

function throwBadgeStyle(type: ThrowType): string {
  switch (type) {
    case 'JUMPTHROW':
    case 'W_JUMPTHROW':
    case 'WALK_JUMPTHROW':
      return 'bg-emerald-400 text-slate-950 border-emerald-200';
    case 'RUNNING':
      return 'bg-amber-400 text-slate-950 border-amber-100';
    case 'RIGHT_CLICK':
    case 'LEFT_RIGHT_CLICK':
      return 'bg-violet-400 text-slate-950 border-violet-200';
    default:
      return 'bg-sky-400 text-slate-950 border-sky-100';
  }
}

function utilityBadgeStyle(type: UtilityType): string {
  switch (type) {
    case 'SMOKE':
      return 'bg-slate-200/15 text-slate-100 border-slate-400/40';
    case 'MOLOTOV':
      return 'bg-orange-500/20 text-orange-300 border-orange-500/40';
    case 'FLASH':
      return 'bg-yellow-400/20 text-yellow-200 border-yellow-400/40';
    case 'HE':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
  }
}

function UtilityIcon({ type, className = 'w-3.5 h-3.5' }: { type: UtilityType; className?: string }) {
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

function getSlotUrl(lu: Lineup, slot: ImageSlot): string {
  if (slot === 'position') return lu.position_image_url;
  if (slot === 'aim') return lu.aim_image_url;
  return lu.result_image_url;
}

export function LineupViewer({
  mapSlug,
  callouts,
  lineups,
  allDestinations,
  selectedDestination,
  onSelectDestination,
  allOrigins,
  selectedOrigin,
  onSelectOrigin,
  selectedLineup,
  onSelectLineup,
  onLineupUpdated,
  onLineupCreated,
  favoriteIds,
  onToggleFavorite,
  searchQuery,
  onSearchQueryChange,
}: LineupViewerProps) {
  const [activeSlotIndex, setActiveSlotIndex] = useState<number>(1); // Default to "2. Mira"
  const [uploadingSlot, setUploadingSlot] = useState<ImageSlot | null>(null);
  const [dragOverStage, setDragOverStage] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [imgVersion, setImgVersion] = useState<number>(Date.now());
  const [fullscreenOpen, setFullscreenOpen] = useState(false);

  // Create Lineup modal state
  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newSide, setNewSide] = useState<SideType>('TR');
  const [newUtility, setNewUtility] = useState<UtilityType>('FLASH');
  const [newFrom, setNewFrom] = useState('');
  const [newTo, setNewTo] = useState('');
  const [newThrow, setNewThrow] = useState<ThrowType>('JUMPTHROW');
  const [newDifficulty, setNewDifficulty] = useState<DifficultyType>('EASY');
  const [newInstructions, setNewInstructions] = useState('');
  const [creating, setCreating] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const activeSlot: ImageSlot = SLOTS[activeSlotIndex].slot;

  // Reset step to "2. Mira" (or "1. Posição" if aim missing) when lineup changes
  useEffect(() => {
    if (!selectedLineup) return;
    if (selectedLineup.aim_image_url) {
      setActiveSlotIndex(1);
    } else if (selectedLineup.position_image_url) {
      setActiveSlotIndex(0);
    }
  }, [selectedLineup?.id]);

  const handleUploadFile = async (slot: ImageSlot, file: File) => {
    if (!selectedLineup) return;
    setUploadError(null);
    setUploadingSlot(slot);
    try {
      const updated = await api.uploadLineupImage(selectedLineup.id, slot, file);
      setImgVersion(Date.now());
      onLineupUpdated(updated);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Erro ao carregar imagem');
    } finally {
      setUploadingSlot(null);
    }
  };

  // Global Ctrl+V pastes image directly into active step
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      if (!selectedLineup || createOpen) return;
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of Array.from(items)) {
        if (item.type.startsWith('image/')) {
          const blob = item.getAsFile();
          if (blob) {
            e.preventDefault();
            void handleUploadFile(activeSlot, blob);
          }
          break;
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  });

  // Left / Right keyboard arrows switch Posição <-> Mira <-> Resultado
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || createOpen) return;
      if (e.key === 'Escape' && fullscreenOpen) {
        setFullscreenOpen(false);
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        setActiveSlotIndex((prev) => (prev + 1) % SLOTS.length);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        setActiveSlotIndex((prev) => (prev - 1 + SLOTS.length) % SLOTS.length);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [fullscreenOpen, createOpen]);

  const handleDropStage = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOverStage(false);
    const file = e.dataTransfer.files?.[0];
    if (file && file.type.startsWith('image/')) {
      void handleUploadFile(activeSlot, file);
    }
  };

  const handleCreateSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim() || !newFrom.trim() || !newTo.trim() || !newInstructions.trim()) return;
    setCreating(true);
    try {
      const created = await api.createLineup({
        map_slug: mapSlug,
        title: newTitle.trim(),
        side: newSide,
        utility_type: newUtility,
        from_callout: newFrom.trim(),
        to_callout: newTo.trim(),
        throw_type: newThrow,
        difficulty: newDifficulty,
        instructions_pt: newInstructions.trim(),
      });
      onLineupCreated(created);
      setCreateOpen(false);
      setNewTitle('');
      setNewInstructions('');
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Erro ao criar lineup');
    } finally {
      setCreating(false);
    }
  };

  const activeUrl = selectedLineup ? getSlotUrl(selectedLineup, activeSlot) : '';
  const versionedActiveUrl = activeUrl ? `${activeUrl}?v=${imgVersion}` : '';
  const isFav = selectedLineup ? favoriteIds.has(selectedLineup.id) : false;

  return (
    <section className="bg-[#0d111a] border border-slate-800/90 rounded-2xl flex flex-col overflow-hidden shadow-2xl">
      <input
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void handleUploadFile(activeSlot, file);
          e.target.value = '';
        }}
      />

      {/* Top Action Bar: Search + + Nova Lineup */}
      <div className="px-4 py-3 border-b border-slate-800/80 bg-[#101521] flex flex-wrap items-center justify-between gap-2">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchQueryChange(e.target.value)}
            placeholder="Pesquisar lineup, callout, flash..."
            className="w-full bg-[#07090e] border border-slate-800 focus:border-amber-400/70 focus:outline-none rounded-lg pl-9 pr-7 py-1.5 text-xs text-slate-100 placeholder:text-slate-500"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => onSearchQueryChange('')}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <button
          type="button"
          onClick={() => {
            setNewFrom(callouts[0]?.name_en ?? 'T Spawn');
            setNewTo(callouts[1]?.name_en ?? 'Window');
            setCreateOpen(true);
          }}
          className="px-3 py-1.5 rounded-lg bg-amber-400 hover:bg-amber-300 text-slate-950 font-extrabold text-xs flex items-center gap-1.5 shadow transition"
        >
          <Plus className="w-3.5 h-3.5 stroke-[3]" />
          <span>Nova Lineup</span>
        </button>
      </div>

      {/* HERO LINEUP SHOWCASE (csnades.gg-style large preview) */}
      {selectedLineup ? (
        <div className="p-4 border-b border-slate-800/80 space-y-3">
          {/* Title + Favorite + Route */}
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 flex-wrap mb-1">
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold border ${utilityBadgeStyle(
                    selectedLineup.utility_type
                  )}`}
                >
                  <UtilityIcon type={selectedLineup.utility_type} />
                  {selectedLineup.utility_type}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-md text-[11px] font-black ${
                    selectedLineup.side === 'CT'
                      ? 'bg-sky-500/20 text-sky-300'
                      : 'bg-amber-500/20 text-amber-300'
                  }`}
                >
                  {selectedLineup.side === 'TR' ? 'T SIDE' : 'CT SIDE'}
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#07090e] border border-slate-800 text-[11px] font-mono">
                  <span className="text-sky-300">{selectedLineup.from_callout}</span>
                  <ArrowRight className="w-3 h-3 text-amber-400" />
                  <span className="text-amber-300 font-bold">{selectedLineup.to_callout}</span>
                </span>
              </div>
              <h2 className="text-lg font-black text-white tracking-tight truncate">
                {selectedLineup.title}
              </h2>
            </div>

            <button
              type="button"
              onClick={() => onToggleFavorite(selectedLineup.id)}
              className={`shrink-0 p-2 rounded-xl border transition ${
                isFav
                  ? 'bg-amber-400/15 border-amber-400/60 text-amber-300'
                  : 'bg-[#090c13] border-slate-800 text-slate-400 hover:text-amber-300 hover:border-amber-400/40'
              }`}
              title={isFav ? 'Remover dos favoritos' : 'Guardar nos favoritos'}
            >
              <Star className={`w-4 h-4 ${isFav ? 'fill-amber-400 text-amber-400' : ''}`} />
            </button>
          </div>

          {/* Large Hero Media Stage */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOverStage(true);
            }}
            onDragLeave={() => setDragOverStage(false)}
            onDrop={handleDropStage}
            className={`relative rounded-xl overflow-hidden bg-black border transition ${
              dragOverStage ? 'border-amber-400 ring-2 ring-amber-400/40' : 'border-slate-800'
            }`}
          >
            {/* Throw Method + Mouse Button HUD Overlay */}
            <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-1.5 pointer-events-none">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-mono font-black tracking-wide border shadow-xl ${throwBadgeStyle(
                  selectedLineup.throw_type
                )}`}
              >
                <MouseButtonIcon
                  left={THROW_META[selectedLineup.throw_type].left}
                  right={THROW_META[selectedLineup.throw_type].right}
                  className="w-4 h-4"
                />
                <span>{THROW_META[selectedLineup.throw_type].label}</span>
              </span>
              <span className="px-2 py-1 rounded-lg text-[11px] font-mono font-bold bg-slate-950/85 text-amber-200 border border-slate-700 backdrop-blur">
                {THROW_META[selectedLineup.throw_type].mouseLabel}
              </span>
            </div>

            {/* Top-Right Upload / Fullscreen Buttons */}
            <div className="absolute top-3 right-3 z-10 flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="p-1.5 rounded-lg bg-slate-950/85 hover:bg-amber-400 hover:text-slate-950 text-slate-200 border border-slate-700 backdrop-blur transition"
                title="Carregar / substituir print deste passo (ou Ctrl+V)"
              >
                <Upload className="w-3.5 h-3.5" />
              </button>
              {versionedActiveUrl && (
                <button
                  type="button"
                  onClick={() => setFullscreenOpen(true)}
                  className="p-1.5 rounded-lg bg-slate-950/85 hover:bg-white hover:text-slate-950 text-slate-200 border border-slate-700 backdrop-blur transition"
                  title="Ecrã inteiro"
                >
                  <Maximize2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            {/* Prev / Next Step Arrows directly on Hero Image */}
            <button
              type="button"
              onClick={() => setActiveSlotIndex((prev) => (prev - 1 + SLOTS.length) % SLOTS.length)}
              className="absolute left-2.5 top-1/2 -translate-y-1/2 z-10 p-2 rounded-full bg-slate-950/80 hover:bg-amber-400 hover:text-slate-950 text-white border border-slate-700 shadow-lg transition"
              title="Passo anterior (←)"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={() => setActiveSlotIndex((prev) => (prev + 1) % SLOTS.length)}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 z-10 p-2 rounded-full bg-slate-950/80 hover:bg-amber-400 hover:text-slate-950 text-white border border-slate-700 shadow-lg transition"
              title="Próximo passo (→)"
            >
              <ChevronRight className="w-5 h-5" />
            </button>

            {uploadingSlot === activeSlot ? (
              <div className="h-[320px] sm:h-[360px] flex items-center justify-center text-sm font-mono text-amber-300 animate-pulse">
                A guardar print...
              </div>
            ) : versionedActiveUrl ? (
              <img
                src={versionedActiveUrl}
                alt={`${selectedLineup.title} — ${SLOTS[activeSlotIndex].label}`}
                onClick={() => setFullscreenOpen(true)}
                className="w-full h-[320px] sm:h-[360px] object-cover cursor-zoom-in"
              />
            ) : (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="w-full h-[320px] sm:h-[360px] flex flex-col items-center justify-center text-slate-400 hover:text-amber-300 transition bg-[#080b12]"
              >
                <Upload className="w-8 h-8 mb-2 opacity-70" />
                <span className="text-sm font-bold">
                  Sem print para {SLOTS[activeSlotIndex].label}
                </span>
                <span className="text-xs text-slate-500 mt-1">
                  Clica, arrasta uma imagem ou faz Ctrl+V para colar agora
                </span>
              </button>
            )}
          </div>

          {/* Step Switcher Pills (1. Posição · 2. Mira · 3. Resultado) */}
          <div className="grid grid-cols-3 gap-2">
            {SLOTS.map((s, idx) => {
              const hasImg = Boolean(getSlotUrl(selectedLineup, s.slot));
              const isCurrent = idx === activeSlotIndex;
              return (
                <button
                  key={s.slot}
                  type="button"
                  onClick={() => setActiveSlotIndex(idx)}
                  className={`py-2 px-3 rounded-xl text-xs font-bold border flex items-center justify-center gap-2 transition ${
                    isCurrent
                      ? 'bg-amber-400 text-slate-950 border-amber-200 shadow'
                      : 'bg-[#090c13] text-slate-300 border-slate-800 hover:border-slate-600'
                  }`}
                >
                  <span>{s.shortLabel}</span>
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      hasImg
                        ? isCurrent
                          ? 'bg-slate-950'
                          : 'bg-emerald-400'
                        : 'bg-slate-600'
                    }`}
                  />
                </button>
              );
            })}
          </div>

          {/* Concise Instruction */}
          <p className="text-xs text-slate-200 leading-relaxed bg-[#080b12] border border-slate-800/80 rounded-xl px-3.5 py-2.5">
            {selectedLineup.instructions_pt}
          </p>

          {uploadError && (
            <p className="text-xs text-rose-300 font-mono bg-rose-500/10 border border-rose-500/30 rounded-lg px-3 py-1.5">
              {uploadError}
            </p>
          )}
        </div>
      ) : (
        <div className="p-10 text-center text-sm text-slate-400 border-b border-slate-800">
          Seleciona um destino no radar à esquerda ou clica em <strong className="text-amber-300">+ Nova Lineup</strong>.
        </div>
      )}

      {/* Quick 1. Onde cai -> 2. De onde sai Filters + Compact Lineup List */}
      <div className="p-3 bg-[#0a0d14] border-b border-slate-800/80 space-y-1.5">
        {allDestinations.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-[10px] font-mono uppercase text-amber-400 font-bold w-20 shrink-0">
              1. Destino:
            </span>
            <button
              type="button"
              onClick={() => onSelectDestination('ALL')}
              className={`px-2 py-0.5 rounded-md text-[11px] font-bold border transition ${
                selectedDestination === 'ALL'
                  ? 'bg-amber-400 text-slate-950 border-amber-300'
                  : 'bg-[#111622] text-slate-400 border-slate-800 hover:text-white'
              }`}
            >
              Todos
            </button>
            {allDestinations.map((dest) => (
              <button
                key={dest}
                type="button"
                onClick={() => onSelectDestination(selectedDestination === dest ? 'ALL' : dest)}
                className={`px-2 py-0.5 rounded-md text-[11px] font-semibold border transition ${
                  selectedDestination === dest
                    ? 'bg-amber-400 text-slate-950 border-amber-300'
                    : 'bg-[#111622] text-slate-300 border-slate-800 hover:border-amber-400/60'
                }`}
              >
                {dest}
              </button>
            ))}
          </div>
        )}

        {allOrigins.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-[10px] font-mono uppercase text-sky-400 font-bold w-20 shrink-0">
              2. Origem:
            </span>
            <button
              type="button"
              onClick={() => onSelectOrigin('ALL')}
              className={`px-2 py-0.5 rounded-md text-[11px] font-bold border transition ${
                selectedOrigin === 'ALL'
                  ? 'bg-sky-400 text-slate-950 border-sky-300'
                  : 'bg-[#111622] text-slate-400 border-slate-800 hover:text-white'
              }`}
            >
              Qualquer
            </button>
            {allOrigins.map((orig) => (
              <button
                key={orig}
                type="button"
                onClick={() => onSelectOrigin(selectedOrigin === orig ? 'ALL' : orig)}
                className={`px-2 py-0.5 rounded-md text-[11px] font-semibold border transition ${
                  selectedOrigin === orig
                    ? 'bg-sky-400 text-slate-950 border-sky-300'
                    : 'bg-[#111622] text-slate-300 border-slate-800 hover:border-sky-400/60'
                }`}
              >
                {orig}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Compact Scrollable Lineups List */}
      <div className="divide-y divide-slate-800/60 max-h-[260px] overflow-y-auto">
        {lineups.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-500">
            Nenhuma lineup encontrada para estes filtros.
          </div>
        ) : (
          lineups.map((lu) => {
            const isSelected = selectedLineup?.id === lu.id;
            const fav = favoriteIds.has(lu.id);
            return (
              <button
                key={lu.id}
                type="button"
                onClick={() => onSelectLineup(lu)}
                className={`w-full text-left px-4 py-2.5 flex items-center justify-between gap-3 transition ${
                  isSelected
                    ? 'bg-amber-400/10 border-l-2 border-l-amber-400'
                    : 'hover:bg-[#131926]'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    {fav && <Star className="w-3 h-3 fill-amber-400 text-amber-400 shrink-0" />}
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${utilityBadgeStyle(
                        lu.utility_type
                      )}`}
                    >
                      {lu.utility_type}
                    </span>
                    <span className="text-xs font-bold text-slate-100 truncate">{lu.title}</span>
                  </div>
                  <p className="text-[11px] font-mono text-slate-400 mt-0.5">
                    {lu.from_callout} → {lu.to_callout} · {THROW_META[lu.throw_type].label}
                  </p>
                </div>
                <span
                  className={`text-[10px] font-black px-1.5 py-0.5 rounded ${
                    lu.side === 'CT' ? 'text-sky-300 bg-sky-500/15' : 'text-amber-300 bg-amber-500/15'
                  }`}
                >
                  {lu.side === 'TR' ? 'T' : 'CT'}
                </span>
              </button>
            );
          })
        )}
      </div>

      {/* Fullscreen Lightbox */}
      {fullscreenOpen && selectedLineup && versionedActiveUrl && (
        <div
          onClick={() => setFullscreenOpen(false)}
          className="fixed inset-0 z-50 bg-black/95 backdrop-blur-sm flex flex-col items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-6xl flex items-center justify-between mb-3"
          >
            <div className="flex items-center gap-2">
              <span className="text-sm font-black text-amber-400">
                {SLOTS[activeSlotIndex].label}
              </span>
              <span className="text-sm font-bold text-white">— {selectedLineup.title}</span>
            </div>
            <button
              type="button"
              onClick={() => setFullscreenOpen(false)}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-white"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          <div
            onClick={(e) => e.stopPropagation()}
            className="relative flex items-center justify-center w-full max-w-6xl"
          >
            <button
              type="button"
              onClick={() => setActiveSlotIndex((prev) => (prev - 1 + SLOTS.length) % SLOTS.length)}
              className="absolute left-3 z-10 p-3 rounded-full bg-slate-950/85 hover:bg-amber-400 hover:text-slate-950 text-white border border-slate-700"
            >
              <ChevronLeft className="w-6 h-6" />
            </button>
            <img
              src={versionedActiveUrl}
              alt={selectedLineup.title}
              className="max-h-[78vh] max-w-full rounded-xl border border-slate-700 shadow-2xl object-contain"
            />
            <button
              type="button"
              onClick={() => setActiveSlotIndex((prev) => (prev + 1) % SLOTS.length)}
              className="absolute right-3 z-10 p-3 rounded-full bg-slate-950/85 hover:bg-amber-400 hover:text-slate-950 text-white border border-slate-700"
            >
              <ChevronRight className="w-6 h-6" />
            </button>
          </div>

          <div
            onClick={(e) => e.stopPropagation()}
            className="mt-3 flex items-center gap-2 bg-[#111622] border border-slate-800 p-1.5 rounded-xl"
          >
            {SLOTS.map((s, idx) => (
              <button
                key={s.slot}
                type="button"
                onClick={() => setActiveSlotIndex(idx)}
                className={`px-3 py-1 rounded-lg text-xs font-bold transition ${
                  idx === activeSlotIndex
                    ? 'bg-amber-400 text-slate-950'
                    : 'text-slate-300 hover:bg-slate-800'
                }`}
              >
                {s.shortLabel}
              </button>
            ))}
            <span className="text-[11px] font-mono text-slate-400 px-2">← / → · Esc</span>
          </div>
        </div>
      )}

      {/* + Nova Lineup Modal */}
      {createOpen && (
        <div
          onClick={() => setCreateOpen(false)}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <form
            onClick={(e) => e.stopPropagation()}
            onSubmit={handleCreateSubmit}
            className="w-full max-w-lg bg-[#101521] border border-slate-700 rounded-2xl p-5 space-y-3 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-black text-white uppercase tracking-wide">
                Nova Lineup ({mapSlug.toUpperCase()})
              </h3>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <input
              type="text"
              required
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Título (ex: Pop-Flash Rampa A)"
              className="w-full bg-[#07090e] border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
            />

            <div className="grid grid-cols-3 gap-2">
              <select
                value={newSide}
                onChange={(e) => setNewSide(e.target.value as SideType)}
                className="bg-[#07090e] border border-slate-700 rounded-lg px-2 py-2 text-xs text-white"
              >
                <option value="TR">Lado T</option>
                <option value="CT">Lado CT</option>
              </select>
              <select
                value={newUtility}
                onChange={(e) => setNewUtility(e.target.value as UtilityType)}
                className="bg-[#07090e] border border-slate-700 rounded-lg px-2 py-2 text-xs text-white"
              >
                <option value="SMOKE">SMOKE</option>
                <option value="FLASH">FLASH</option>
                <option value="MOLOTOV">MOLOTOV</option>
                <option value="HE">HE</option>
              </select>
              <select
                value={newDifficulty}
                onChange={(e) => setNewDifficulty(e.target.value as DifficultyType)}
                className="bg-[#07090e] border border-slate-700 rounded-lg px-2 py-2 text-xs text-white"
              >
                <option value="EASY">Fácil</option>
                <option value="MEDIUM">Média</option>
                <option value="HARD">Difícil</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                required
                list="callouts-datalist"
                value={newFrom}
                onChange={(e) => setNewFrom(e.target.value)}
                placeholder="Origem (ex: A Ramp)"
                className="bg-[#07090e] border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
              />
              <input
                type="text"
                required
                list="callouts-datalist"
                value={newTo}
                onChange={(e) => setNewTo(e.target.value)}
                placeholder="Destino (ex: Ticket)"
                className="bg-[#07090e] border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
              />
              <datalist id="callouts-datalist">
                {callouts.map((c) => (
                  <option key={c.id} value={c.name_en} />
                ))}
              </datalist>
            </div>

            <select
              value={newThrow}
              onChange={(e) => setNewThrow(e.target.value as ThrowType)}
              className="w-full bg-[#07090e] border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
            >
              {(Object.keys(THROW_META) as ThrowType[]).map((t) => (
                <option key={t} value={t}>
                  {THROW_META[t].label} — {THROW_META[t].mouseLabel}
                </option>
              ))}
            </select>

            <textarea
              required
              rows={3}
              value={newInstructions}
              onChange={(e) => setNewInstructions(e.target.value)}
              placeholder="Instruções curtas em PT (depois podes colar os prints com Ctrl+V!)"
              className="w-full bg-[#07090e] border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
            />

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="px-3 py-2 rounded-lg bg-slate-800 text-slate-300 text-xs font-bold"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={creating}
                className="px-4 py-2 rounded-lg bg-amber-400 hover:bg-amber-300 text-slate-950 text-xs font-black"
              >
                {creating ? 'A guardar...' : 'Criar Lineup'}
              </button>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}
