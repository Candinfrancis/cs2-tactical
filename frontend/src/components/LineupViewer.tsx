import { DragEvent, useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Flame,
  Maximize2,
  Search,
  Sparkles,
  Upload,
  Wind,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../api';
import type { Lineup, SideType, UtilityType } from '../types';

type ImageSlot = 'position' | 'aim' | 'result';

interface LineupViewerProps {
  lineups: Lineup[];
  allOrigins: string[];
  selectedOrigin: string;
  onSelectOrigin: (origin: string) => void;
  allDestinations: string[];
  selectedDestination: string;
  onSelectDestination: (dest: string) => void;
  selectedLineup: Lineup | null;
  onSelectLineup: (lineup: Lineup) => void;
  onLineupUpdated: (updated: Lineup) => void;
  sideFilter: SideType | 'ALL';
  onSideFilterChange: (side: SideType | 'ALL') => void;
  utilityFilter: UtilityType | 'ALL';
  onUtilityFilterChange: (utility: UtilityType | 'ALL') => void;
  searchQuery: string;
  onSearchQueryChange: (q: string) => void;
}

interface ThrowMeta {
  label: string;
  mouseLabel: string;
  left: boolean;
  right: boolean;
}

const THROW_META: Record<Lineup['throw_type'], ThrowMeta> = {
  JUMPTHROW: { label: 'LMB + JUMPTHROW', mouseLabel: 'Botão Esq. + Jump', left: true, right: false },
  W_JUMPTHROW: { label: 'W + LMB + JUMPTHROW', mouseLabel: 'W + Botão Esq. + Jump', left: true, right: false },
  LEFT_CLICK: { label: 'LMB (BOTÃO ESQ.)', mouseLabel: 'Botão Esquerdo', left: true, right: false },
  RIGHT_CLICK: { label: 'RMB (BOTÃO DIR.)', mouseLabel: 'Botão Direito', left: false, right: true },
  LEFT_RIGHT_CLICK: { label: 'LMB + RMB (2 BOTÕES)', mouseLabel: 'Esquerdo + Direito', left: true, right: true },
  RUNNING: { label: 'CORRER + LMB', mouseLabel: 'Correr + Botão Esq.', left: true, right: false },
  WALK_JUMPTHROW: { label: 'ANDAR + LMB + JUMP', mouseLabel: 'Shift + Botão Esq. + Jump', left: true, right: false },
};

function MouseButtonIcon({ left, right, className = 'w-4 h-4' }: { left: boolean; right: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      {/* Mouse outer shell */}
      <rect x="5" y="2" width="14" height="20" rx="7" stroke="currentColor" strokeWidth="2" />
      {/* Left button fill */}
      {left && <path d="M6 9V8.5C6 5.46 8.46 3 11.5 3H12V9H6Z" fill="currentColor" />}
      {/* Right button fill */}
      {right && <path d="M18 9V8.5C18 5.46 15.54 3 12.5 3H12V9H18Z" fill="currentColor" />}
      {/* Divider lines */}
      <line x1="12" y1="2.5" x2="12" y2="10" stroke="currentColor" strokeWidth="1.8" />
      <line x1="5.5" y1="10" x2="18.5" y2="10" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}

function throwBadgeStyle(type: Lineup['throw_type']): string {
  switch (type) {
    case 'JUMPTHROW':
    case 'W_JUMPTHROW':
    case 'WALK_JUMPTHROW':
      return 'bg-emerald-500 text-slate-950 border-emerald-200';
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
  allOrigins,
  selectedOrigin,
  onSelectOrigin,
  allDestinations,
  selectedDestination,
  onSelectDestination,
  selectedLineup,
  onSelectLineup,
  onLineupUpdated,
  sideFilter,
  onSideFilterChange,
  utilityFilter,
  onUtilityFilterChange,
  searchQuery,
  onSearchQueryChange,
}: LineupViewerProps) {
  const [uploadingSlot, setUploadingSlot] = useState<ImageSlot | null>(null);
  const [activePasteSlot, setActivePasteSlot] = useState<ImageSlot | null>(null);
  const [dragOverSlot, setDragOverSlot] = useState<ImageSlot | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [imgVersion, setImgVersion] = useState<number>(Date.now());
  const [zoomIndex, setZoomIndex] = useState<number | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const pendingSlotRef = useRef<ImageSlot>('position');

  const zoomGallery = selectedLineup
    ? (
        [
          { slot: 'position' as const, label: '1. Posição', url: selectedLineup.position_image_url },
          { slot: 'aim' as const, label: '2. Mira', url: selectedLineup.aim_image_url },
          { slot: 'result' as const, label: '3. Resultado', url: selectedLineup.result_image_url },
        ]
      )
        .filter((item) => Boolean(item.url))
        .map((item) => ({
          ...item,
          versionedUrl: `${item.url}?v=${imgVersion}`,
        }))
    : [];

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

  // Support Ctrl+V paste directly from clipboard into the active/hovered slot
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      if (!selectedLineup || !activePasteSlot) return;
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of Array.from(items)) {
        if (item.type.startsWith('image/')) {
          const blob = item.getAsFile();
          if (blob) {
            e.preventDefault();
            void handleUploadFile(activePasteSlot, blob);
          }
          break;
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  });

  // Keyboard navigation in Lightbox (Left/Right arrows + Escape)
  useEffect(() => {
    if (zoomIndex === null) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setZoomIndex(null);
      } else if (e.key === 'ArrowRight' && zoomGallery.length > 1) {
        e.preventDefault();
        setZoomIndex((prev) => (prev === null ? null : (prev + 1) % zoomGallery.length));
      } else if (e.key === 'ArrowLeft' && zoomGallery.length > 1) {
        e.preventDefault();
        setZoomIndex((prev) =>
          prev === null ? null : (prev - 1 + zoomGallery.length) % zoomGallery.length
        );
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [zoomIndex, zoomGallery.length]);

  const openZoomForSlot = (slot: ImageSlot) => {
    const idx = zoomGallery.findIndex((g) => g.slot === slot);
    if (idx !== -1) setZoomIndex(idx);
  };

  const triggerFilePicker = (slot: ImageSlot) => {
    pendingSlotRef.current = slot;
    fileInputRef.current?.click();
  };

  const handleDrop = (slot: ImageSlot, e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOverSlot(null);
    const file = e.dataTransfer.files?.[0];
    if (file && file.type.startsWith('image/')) {
      void handleUploadFile(slot, file);
    }
  };

  return (
    <section className="bg-hud-panel border border-hud-border rounded-xl flex flex-col overflow-hidden">
      {/* Hidden File Picker */}
      <input
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) {
            void handleUploadFile(pendingSlotRef.current, file);
          }
          e.target.value = '';
        }}
      />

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

        {/* 1-Click Flow: 1. Onde cai -> 2. De onde sai */}
        {(allDestinations.length > 0 || allOrigins.length > 0) && (
          <div className="space-y-1.5 pt-1 border-t border-hud-border/50">
            {allDestinations.length > 0 && (
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[10px] font-mono uppercase text-amber-300 font-bold w-24 shrink-0">
                  1. Onde cai:
                </span>
                <button
                  type="button"
                  onClick={() => onSelectDestination('ALL')}
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border transition ${
                    selectedDestination === 'ALL'
                      ? 'bg-amber-400 text-slate-950 border-amber-300'
                      : 'bg-hud-bg text-slate-400 border-hud-border hover:text-slate-100'
                  }`}
                >
                  Todos
                </button>
                {allDestinations.map((dest) => (
                  <button
                    key={dest}
                    type="button"
                    onClick={() =>
                      onSelectDestination(selectedDestination === dest ? 'ALL' : dest)
                    }
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border transition ${
                      selectedDestination === dest
                        ? 'bg-amber-400 text-slate-950 border-amber-300 shadow'
                        : 'bg-hud-bg text-slate-300 border-hud-border hover:border-amber-400/70 hover:text-amber-200'
                    }`}
                  >
                    {dest}
                  </button>
                ))}
              </div>
            )}

            {allOrigins.length > 0 && (
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[10px] font-mono uppercase text-sky-300 font-bold w-24 shrink-0">
                  2. De onde sai:
                </span>
                <button
                  type="button"
                  onClick={() => onSelectOrigin('ALL')}
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border transition ${
                    selectedOrigin === 'ALL'
                      ? 'bg-sky-400 text-slate-950 border-sky-300'
                      : 'bg-hud-bg text-slate-400 border-hud-border hover:text-slate-100'
                  }`}
                >
                  Qualquer
                </button>
                {allOrigins.map((orig) => (
                  <button
                    key={orig}
                    type="button"
                    onClick={() =>
                      onSelectOrigin(selectedOrigin === orig ? 'ALL' : orig)
                    }
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold border transition ${
                      selectedOrigin === orig
                        ? 'bg-sky-400 text-slate-950 border-sky-300 shadow'
                        : 'bg-hud-bg text-slate-300 border-hud-border hover:border-sky-400/70 hover:text-sky-200'
                    }`}
                  >
                    {orig}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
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
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  <MouseButtonIcon
                    left={THROW_META[selectedLineup.throw_type].left}
                    right={THROW_META[selectedLineup.throw_type].right}
                    className="w-3.5 h-3.5"
                  />
                  {THROW_META[selectedLineup.throw_type].label}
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

          {uploadError && (
            <p className="text-xs text-rose-300 font-mono bg-rose-500/10 border border-rose-500/30 rounded px-2.5 py-1.5">
              {uploadError}
            </p>
          )}

          {/* 3-Panel Interactive Reference Slots (Position, Aim, Result) */}
          <div className="grid grid-cols-3 gap-2">
            {(
              [
                { slot: 'position', label: '1. Posição', url: selectedLineup.position_image_url },
                { slot: 'aim', label: '2. Mira', url: selectedLineup.aim_image_url },
                { slot: 'result', label: '3. Resultado', url: selectedLineup.result_image_url },
              ] as const
            ).map((item) => {
              const isUploading = uploadingSlot === item.slot;
              const isDragOver = dragOverSlot === item.slot;
              const versionedUrl = item.url ? `${item.url}?v=${imgVersion}` : '';

              return (
                <div
                  key={item.slot}
                  onMouseEnter={() => setActivePasteSlot(item.slot)}
                  onMouseLeave={() =>
                    setActivePasteSlot((prev) => (prev === item.slot ? null : prev))
                  }
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragOverSlot(item.slot);
                  }}
                  onDragLeave={() => setDragOverSlot(null)}
                  onDrop={(e) => handleDrop(item.slot, e)}
                  className={`rounded-lg border overflow-hidden flex flex-col transition ${
                    isDragOver
                      ? 'border-amber-400 bg-amber-500/10'
                      : 'border-hud-border bg-hud-bg hover:border-slate-500'
                  }`}
                >
                  <div className="px-2 py-1 text-[10px] font-mono font-bold uppercase text-slate-300 border-b border-hud-border/70 flex items-center justify-between">
                    <span>{item.label}</span>
                    <button
                      type="button"
                      onClick={() => triggerFilePicker(item.slot)}
                      title="Carregar / substituir print"
                      className="text-slate-400 hover:text-amber-300 transition"
                    >
                      <Upload className="w-3 h-3" />
                    </button>
                  </div>

                  {isUploading ? (
                    <div className="h-28 flex items-center justify-center text-[11px] font-mono text-amber-300 animate-pulse">
                      A guardar...
                    </div>
                  ) : versionedUrl ? (
                    <div className="relative group h-28 bg-black">
                      <img
                        src={versionedUrl}
                        alt={`${selectedLineup.title} - ${item.label}`}
                        onClick={() => openZoomForSlot(item.slot)}
                        className="w-full h-full object-cover cursor-zoom-in"
                      />
                      {item.slot === 'aim' && (
                        <span
                          className={`absolute top-1.5 left-1.5 inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-mono font-extrabold tracking-wide border shadow-lg pointer-events-none ${throwBadgeStyle(
                            selectedLineup.throw_type
                          )}`}
                        >
                          <MouseButtonIcon
                            left={THROW_META[selectedLineup.throw_type].left}
                            right={THROW_META[selectedLineup.throw_type].right}
                            className="w-3 h-3"
                          />
                          {THROW_META[selectedLineup.throw_type].label}
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => openZoomForSlot(item.slot)}
                        className="absolute bottom-1.5 right-1.5 p-1 rounded bg-slate-950/80 text-slate-200 opacity-0 group-hover:opacity-100 transition"
                        title="Ampliar imagem"
                      >
                        <Maximize2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => triggerFilePicker(item.slot)}
                      className="h-28 flex flex-col items-center justify-center text-slate-400 hover:text-amber-300 px-2 text-center transition"
                    >
                      <Upload className="w-4 h-4 mb-1 opacity-75" />
                      <span className="text-[10px] font-semibold">Carregar Print</span>
                      <span className="text-[9px] text-slate-500 mt-0.5">
                        ou arrasta / Ctrl+V
                      </span>
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Lineups List */}
      <div className="divide-y divide-hud-border/60 max-h-[300px] overflow-y-auto">
        {lineups.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-400">
            Nenhuma lineup encontrada com os filtros atuais.
          </div>
        ) : (
          lineups.map((lu) => {
            const isSelected = selectedLineup?.id === lu.id;
            const imgCount = [lu.position_image_url, lu.aim_image_url, lu.result_image_url].filter(
              Boolean
            ).length;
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
                    {lu.from_callout} → {lu.to_callout} · {THROW_META[lu.throw_type].label}
                  </p>
                </div>

                {imgCount > 0 && (
                  <span className="shrink-0 text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    {imgCount}/3 IMG
                  </span>
                )}
              </button>
            );
          })
        )}
      </div>

      {/* Fullscreen Lightbox Modal with Arrow Navigation */}
      {zoomIndex !== null && zoomGallery[zoomIndex] && selectedLineup && (
        <div
          onClick={() => setZoomIndex(null)}
          className="fixed inset-0 z-50 bg-black/92 backdrop-blur-sm flex flex-col items-center justify-center p-4"
        >
          {/* Top Bar */}
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-6xl flex items-center justify-between mb-3 gap-3"
          >
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-sm font-extrabold text-amber-400 shrink-0">
                {zoomGallery[zoomIndex].label}
              </span>
              <span className="text-sm font-semibold text-slate-200 truncate">
                — {selectedLineup.title}
              </span>
              <span className="text-xs font-mono text-slate-400 shrink-0">
                ({zoomIndex + 1}/{zoomGallery.length})
              </span>
            </div>
            <button
              type="button"
              onClick={() => setZoomIndex(null)}
              className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
              title="Fechar (Esc)"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Image + Prev/Next Arrows */}
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative flex items-center justify-center w-full max-w-6xl"
          >
            {zoomGallery.length > 1 && (
              <button
                type="button"
                onClick={() =>
                  setZoomIndex((zoomIndex - 1 + zoomGallery.length) % zoomGallery.length)
                }
                className="absolute left-2 sm:left-4 z-10 p-2.5 rounded-full bg-slate-950/85 hover:bg-amber-500 hover:text-slate-950 text-white border border-slate-600 shadow-xl transition"
                title="Imagem anterior (←)"
              >
                <ChevronLeft className="w-6 h-6" />
              </button>
            )}

            <div className="relative inline-flex items-center justify-center">
              <img
                src={zoomGallery[zoomIndex].versionedUrl}
                alt={`${selectedLineup.title} — ${zoomGallery[zoomIndex].label}`}
                className="max-h-[75vh] max-w-full rounded-lg border border-hud-border shadow-2xl object-contain"
              />

              {/* High-contrast HUD Throw Type + Mouse Button + Route overlay right on the image */}
              <div className="absolute top-3 left-3 flex flex-wrap items-center gap-2 pointer-events-none">
                <span
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs sm:text-sm font-mono font-black tracking-wider border shadow-xl ${throwBadgeStyle(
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
                <span className="px-2.5 py-1.5 rounded-md text-xs font-mono font-bold bg-slate-950/90 text-amber-200 border border-slate-600 shadow-xl">
                  {THROW_META[selectedLineup.throw_type].mouseLabel}
                </span>
                <span className="px-2.5 py-1.5 rounded-md text-xs font-mono font-bold bg-slate-950/85 text-slate-100 border border-slate-600 shadow-xl">
                  {selectedLineup.from_callout} → {selectedLineup.to_callout}
                </span>
              </div>
            </div>

            {zoomGallery.length > 1 && (
              <button
                type="button"
                onClick={() => setZoomIndex((zoomIndex + 1) % zoomGallery.length)}
                className="absolute right-2 sm:right-4 z-10 p-2.5 rounded-full bg-slate-950/85 hover:bg-amber-500 hover:text-slate-950 text-white border border-slate-600 shadow-xl transition"
                title="Próxima imagem (→)"
              >
                <ChevronRight className="w-6 h-6" />
              </button>
            )}
          </div>

          {/* Bottom Step Switcher Pills + Quick Instruction */}
          <div
            onClick={(e) => e.stopPropagation()}
            className="mt-3 w-full max-w-5xl flex flex-col items-center gap-2"
          >
            <p className="text-xs sm:text-sm text-slate-200 text-center bg-hud-panel/90 border border-hud-border px-4 py-1.5 rounded-lg">
              {selectedLineup.instructions_pt}
            </p>
            {zoomGallery.length > 1 && (
              <div className="flex items-center gap-2 bg-hud-panel/90 border border-hud-border p-1.5 rounded-xl">
                {zoomGallery.map((g, idx) => (
                  <button
                    key={g.slot}
                    type="button"
                    onClick={() => setZoomIndex(idx)}
                    className={`px-3 py-1 rounded-lg text-xs font-bold transition ${
                      idx === zoomIndex
                        ? 'bg-amber-400 text-slate-950 shadow'
                        : 'text-slate-300 hover:bg-slate-800'
                    }`}
                  >
                    {g.label}
                  </button>
                ))}
                <span className="hidden sm:inline text-[11px] font-mono text-slate-400 pl-2 pr-1">
                  usa ← / → ou Esc
                </span>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
