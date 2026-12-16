import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import type { BackgroundJobInfo, LocalDemoFile, ProBenchmarkV2 } from '../types';

interface DemoLibraryManagerProps {
  mode: 'mine' | 'pro';
  playerName: string;
  selectedMap: string;
  lastJobNotice: string | null;
  onOpenMatch: (matchId: number) => void;
}

export function DemoLibraryManager({
  mode,
  playerName,
  selectedMap,
  lastJobNotice,
  onOpenMatch,
}: DemoLibraryManagerProps) {
  const [localDemos, setLocalDemos] = useState<LocalDemoFile[]>([]);
  const [jobs, setJobs] = useState<BackgroundJobInfo[]>([]);
  const [benchmarks, setBenchmarks] = useState<ProBenchmarkV2[]>([]);
  const [matches, setMatches] = useState<
    Array<{
      id: number;
      map_slug: string;
      score_us: number;
      score_them: number;
      result: string;
      demo_type?: string;
      analyzed_player?: string;
    }>
  >([]);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [queuingPending, setQueuingPending] = useState(false);
  const [storageInfo, setStorageInfo] = useState<{
    total_mb: number;
    raw_dem_count: number;
    raw_dem_mb: number;
    compressed_count: number;
    estimated_reclaimable_mb: number;
  } | null>(null);
  const [watcherInfo, setWatcherInfo] = useState<{
    active: boolean;
    watch_dirs: string[];
    supported_extensions: string[];
  } | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [demosRes, jobsRes, matchesRes, storRes, watchRes] = await Promise.all([
        api.listLocalDemos(),
        api.getJobs(),
        api.getAnalyticsMatches(undefined, 30),
        api.getDemosStorage().catch(() => null),
        api.getWatcherStatus().catch(() => null),
      ]);
      setLocalDemos(demosRes);
      setJobs(jobsRes.slice(0, 8));
      setMatches(matchesRes.filter((m) => (m.demo_type ?? 'mine') === mode));
      if (storRes) setStorageInfo(storRes);
      if (watchRes) setWatcherInfo(watchRes);

      if (mode === 'pro') {
        const proRows = await api.getProBenchmarks(selectedMap);
        setBenchmarks(proRows);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar gestor de demos');
    }
  }, [mode, selectedMap]);

  useEffect(() => {
    loadData();
  }, [loadData, lastJobNotice]);

  const handleUploadFiles = async (fileList: FileList | File[]) => {
    const allFiles = Array.from(fileList);
    if (allFiles.length === 0) return;

    const validFiles = allFiles.filter((f) => {
      const lower = f.name.toLowerCase();
      return (
        lower.endsWith('.dem') ||
        lower.endsWith('.dem.gz') ||
        lower.endsWith('.dem.zst') ||
        lower.endsWith('.zst')
      );
    });
    const skipped = allFiles.length - validFiles.length;

    if (validFiles.length === 0) {
      setError('Formato inválido. Seleciona um ou mais ficheiros .dem, .dem.gz ou .dem.zst.');
      return;
    }

    setUploading(true);
    setError(null);
    setStatusMsg(null);
    const parseMode = mode === 'mine' ? 'player_profile' : 'pro_benchmark';
    let uploaded = 0;
    const failed: string[] = [];

    try {
      for (let i = 0; i < validFiles.length; i++) {
        const file = validFiles[i];
        setStatusMsg(`A enviar ${i + 1}/${validFiles.length}: ${file.name}...`);
        try {
          await api.uploadDemo(file, parseMode, playerName || undefined);
          uploaded += 1;
        } catch {
          failed.push(file.name);
        }
      }

      const parts = [`${uploaded}/${validFiles.length} demo(s) enviadas para análise em background.`];
      if (skipped > 0) parts.push(`${skipped} ficheiro(s) ignorados (formato inválido).`);
      setStatusMsg(parts.join(' '));
      if (failed.length > 0) {
        setError(`Falha ao enviar: ${failed.join(', ')}`);
      }
      await loadData();
    } finally {
      setUploading(false);
    }
  };

  const handleParseExisting = async (filename: string) => {
    setError(null);
    setStatusMsg(`A analisar ${filename}...`);
    try {
      const parseMode = mode === 'mine' ? 'player_profile' : 'pro_benchmark';
      const res = await api.parseLocalDemo(filename, playerName || undefined, parseMode);
      setStatusMsg(res.message_pt || `Demo ${filename} analisada.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao analisar demo');
    }
  };

  const handleOptimizeStorage = async (action: 'compress_zst' | 'db_only') => {
    setOptimizing(true);
    setError(null);
    try {
      const res = await api.optimizeDemosStorage(action);
      setStatusMsg(
        `Otimização concluída (${res.processed_files} ficheiro(s)): ${res.freed_mb} MB libertados!`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao otimizar espaço');
    } finally {
      setOptimizing(false);
    }
  };

  const handleParsePending = async () => {
    setQueuingPending(true);
    setError(null);
    try {
      const res = await api.parsePendingDemos(mode, playerName || undefined);
      setStatusMsg(res.message_pt);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao analisar demos pendentes');
    } finally {
      setQueuingPending(false);
    }
  };

  const folderDemos = localDemos.filter((d) => {
    const normPath = d.path.replace(/\\/g, '/').toLowerCase();
    const isProFolder = normPath.includes('/pro/') || d.filename.toLowerCase().startsWith('pro/');
    return mode === 'pro' ? isProFolder : !isProFolder;
  });
  const pendingDemos = folderDemos.filter((d) => !d.is_parsed);

  return (
    <div className="max-w-[1920px] mx-auto p-4 space-y-4">
      {/* Header + Drag & Drop Upload Zone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          if (e.dataTransfer.files?.length) {
            handleUploadFiles(e.dataTransfer.files);
          }
        }}
        className={`rounded-xl border-2 border-dashed p-6 text-center transition ${
          isDragging
            ? 'border-sky-400 bg-sky-500/10'
            : 'border-slate-700 bg-[#0e131e] hover:border-slate-500'
        }`}
      >
        <h2 className="text-base font-bold text-white">
          {mode === 'mine'
            ? 'Minhas Demos — Upload & Análise Pessoal'
            : 'Biblioteca Pro — Demos de Referência (FACEIT Lvl 10 / Pros)'}
        </h2>
        <p className="text-xs text-slate-400 mt-1">
          Arrasta um ou vários ficheiros <code className="text-sky-300">.dem</code>,{' '}
          <code className="text-sky-300">.dem.gz</code> ou{' '}
          <code className="text-sky-300">.dem.zst</code> (FACEIT) — descomprime automaticamente.
        </p>
        {watcherInfo?.active && (
          <div className="mt-2 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-[10px] text-emerald-300">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            <span>Auto-Watcher ativo ({watcherInfo.supported_extensions.join(', ')})</span>
          </div>
        )}

        <div className="mt-4 flex items-center justify-center gap-3">
          <label className="cursor-pointer px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-bold text-white transition">
            {uploading ? 'A enviar...' : 'Selecionar Demos (.dem / .gz / .zst)'}
            <input
              type="file"
              accept=".dem,.gz,.zst"
              multiple
              className="hidden"
              disabled={uploading}
              onChange={(e) => {
                if (e.target.files?.length) {
                  handleUploadFiles(e.target.files);
                }
                e.target.value = '';
              }}
            />
          </label>
          <button
            type="button"
            onClick={loadData}
            className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 transition"
          >
            Atualizar Lista
          </button>
        </div>

        {statusMsg && (
          <p className="mt-3 text-xs text-emerald-300 font-medium">{statusMsg}</p>
        )}
        {error && <p className="mt-3 text-xs text-rose-300 font-mono">{error}</p>}
      </div>

      {/* Disk Space & Compression Panel */}
      {storageInfo && (
        <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-bold text-white">Espaço em Disco:</span>
            <span className="font-mono text-sky-300">{storageInfo.total_mb} MB</span>
            <span className="text-slate-400">
              ({storageInfo.raw_dem_count} .dem brutos = {storageInfo.raw_dem_mb} MB ·{' '}
              {storageInfo.compressed_count} comprimidos .zst)
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={optimizing || storageInfo.raw_dem_count === 0}
              onClick={() => handleOptimizeStorage('compress_zst')}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white font-bold transition"
            >
              {optimizing ? 'A otimizar...' : 'Comprimir .dem → .zst (~70% menor)'}
            </button>
            <button
              type="button"
              disabled={optimizing || storageInfo.raw_dem_count === 0}
              onClick={() => handleOptimizeStorage('db_only')}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-rose-600/80 disabled:opacity-40 text-slate-200 hover:text-white font-semibold transition"
            >
              Limpar .dem já analisados
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Background Jobs Status */}
        <div className="lg:col-span-5 rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
          <h3 className="text-sm font-bold text-white">Estado dos Jobs em Background</h3>
          {jobs.length === 0 ? (
            <p className="text-xs text-slate-500">Nenhum job registado ainda.</p>
          ) : (
            <div className="space-y-2">
              {jobs.map((job) => (
                <div
                  key={job.id}
                  className="rounded-lg bg-[#090d16] border border-slate-800 p-2.5 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-slate-300 truncate max-w-[65%]">
                      {job.job_type} ({job.id.slice(0, 8)})
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        job.status === 'COMPLETED'
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : job.status === 'FAILED'
                            ? 'bg-rose-500/20 text-rose-300'
                            : 'bg-sky-500/20 text-sky-300'
                      }`}
                    >
                      {job.status} ({job.progress_pct}%)
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full transition-all ${
                        job.status === 'FAILED' ? 'bg-rose-500' : 'bg-sky-500'
                      }`}
                      style={{ width: `${job.progress_pct}%` }}
                    />
                  </div>
                  {job.error && <p className="text-[11px] text-rose-400">{job.error}</p>}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Local Files & Parsed Matches */}
        <div className="lg:col-span-7 space-y-4">
          {/* Local Disk Demos */}
          <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-white">
                Ficheiros Locais ({mode === 'mine' ? 'data/demos/' : 'data/demos/pro/'})
              </h3>
              <button
                type="button"
                disabled={queuingPending || pendingDemos.length === 0}
                onClick={handleParsePending}
                className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 disabled:opacity-40 text-xs font-bold text-white transition"
              >
                {queuingPending
                  ? 'A colocar em fila...'
                  : `Analisar Pendentes (${pendingDemos.length})`}
              </button>
            </div>
            {folderDemos.length === 0 ? (
              <p className="text-xs text-slate-500">
                Sem ficheiros nesta pasta. Faz upload acima ou copia ficheiros .dem/.dem.gz diretamente para a pasta.
              </p>
            ) : (
              <div className="divide-y divide-slate-800">
                {folderDemos.map((d) => (
                  <div
                    key={d.path}
                    className="py-2 flex items-center justify-between gap-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-white">{d.filename}</span>
                      <span className="text-slate-500 font-mono">{d.size_mb} MB</span>
                      {d.is_parsed ? (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300">
                          Analisada
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300">
                          Pendente
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleParseExisting(d.filename)}
                      className="px-3 py-1 rounded-lg bg-slate-800 hover:bg-sky-600 text-slate-200 hover:text-white font-semibold transition"
                    >
                      {d.is_parsed ? 'Re-analisar' : 'Analisar Agora'}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Pro Benchmarks Table when in Pro Library mode */}
          {mode === 'pro' && (
            <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
              <h3 className="text-sm font-bold text-white">
                Benchmarks Pro Ativos — {selectedMap.toUpperCase()}
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-[11px] uppercase text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2">Lado</th>
                      <th className="py-2">ADR</th>
                      <th className="py-2">K/D</th>
                      <th className="py-2">HS%</th>
                      <th className="py-2">Opening%</th>
                      <th className="py-2">Trades%</th>
                      <th className="py-2">Util/R</th>
                      <th className="py-2">Demos Pro</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 font-mono">
                    {benchmarks.map((b) => (
                      <tr key={b.id}>
                        <td className="py-2 font-bold text-amber-300">{b.side}</td>
                        <td className="py-2 text-white">{b.avg_adr}</td>
                        <td className="py-2 text-white">{b.avg_kd}</td>
                        <td className="py-2 text-white">{b.avg_hs_pct}%</td>
                        <td className="py-2 text-white">{b.avg_opening_success_pct}%</td>
                        <td className="py-2 text-white">{b.avg_trade_pct}%</td>
                        <td className="py-2 text-white">{b.avg_util_per_round}</td>
                        <td className="py-2 text-slate-400">{b.sample_demos}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Parsed Matches List */}
          <div className="rounded-xl bg-[#0e131e] border border-slate-800 p-4 space-y-3">
            <h3 className="text-sm font-bold text-white">
              Partidas Analisadas ({matches.length})
            </h3>
            {matches.length === 0 ? (
              <p className="text-xs text-slate-500">Nenhuma partida analisada nesta categoria.</p>
            ) : (
              <div className="divide-y divide-slate-800">
                {matches.map((m) => (
                  <div
                    key={m.id}
                    className="py-2 flex items-center justify-between gap-3 text-xs"
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="font-bold text-white uppercase">{m.map_slug}</span>
                      <span className="font-mono text-slate-300">
                        {m.score_us}-{m.score_them}
                      </span>
                      <span className="text-slate-400">{m.result}</span>
                      {m.analyzed_player && (
                        <span className="text-sky-300">({m.analyzed_player})</span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => onOpenMatch(m.id)}
                      className="px-3 py-1 rounded-lg bg-slate-800 hover:bg-sky-600 text-slate-200 hover:text-white font-semibold transition"
                    >
                      Abrir no Coach IA →
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
