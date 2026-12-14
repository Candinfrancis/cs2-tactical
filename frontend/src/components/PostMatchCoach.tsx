import { DragEvent, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Download,
  ExternalLink,
  FileArchive,
  RefreshCw,
  Target,
  TrendingUp,
  Trophy,
  Upload,
} from 'lucide-react';
import { api } from '../api';
import type { CoachingReport, LocalDemoFile } from '../types';

interface PostMatchCoachProps {
  selectedMap: string;
}

export function PostMatchCoach({ selectedMap }: PostMatchCoachProps) {
  const [nickname, setNickname] = useState('');
  const [useAi, setUseAi] = useState(false);
  const [demoMode, setDemoMode] = useState<'pro_benchmark' | 'player_profile'>('pro_benchmark');
  const [dragOver, setDragOver] = useState(false);
  const [report, setReport] = useState<CoachingReport | null>(null);
  const [demos, setDemos] = useState<LocalDemoFile[]>([]);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const demoInputRef = useRef<HTMLInputElement | null>(null);

  const loadData = async (aiFlag = useAi) => {
    try {
      const [rep, localDemos] = await Promise.all([
        api.getCoachingReport(selectedMap, aiFlag),
        api.listLocalDemos(),
      ]);
      setReport(rep);
      setDemos(localDemos);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erro ao carregar relatório pós-jogo');
    }
  };

  useEffect(() => {
    void loadData(useAi);
  }, [selectedMap, useAi]);

  const handleSyncFaceitMatches = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.syncMyFaceitMatches(nickname);
      setFeedback(res.message_pt);
      await loadData(useAi);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erro ao sincronizar jogos FACEIT');
    } finally {
      setBusy(false);
    }
  };

  const handleParseDemo = async (
    filename: string,
    mode: 'player_profile' | 'pro_benchmark' = demoMode
  ) => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.parseLocalDemo(filename, nickname, mode);
      setFeedback(res.message_pt);
      await loadData(useAi);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erro ao analisar demo');
    } finally {
      setBusy(false);
    }
  };

  const handleUploadDemoFile = async (file: File) => {
    setBusy(true);
    setFeedback(`A enviar e analisar ${file.name} com demoparser2...`);
    try {
      const res = await api.uploadDemo(file, demoMode, nickname);
      setFeedback(res.message_pt);
      await loadData(useAi);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Erro ao enviar demo');
    } finally {
      setBusy(false);
    }
  };

  const handleDropDemo = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleUploadDemoFile(file);
  };

  return (
    <div className="max-w-[1600px] w-full mx-auto p-4 space-y-4">
      {/* Control Bar: FACEIT Sync + AI Toggle */}
      <div className="bg-hud-panel border border-hud-border rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-amber-400" />
            Análise Pós-Jogo & Coach Pessoal
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Vai buscar os teus últimos jogos/demos da FACEIT ou analisa ficheiros <code className="text-slate-200">.dem</code> em <code className="text-slate-200">data/demos/</code> e compara com os Top Performers.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={nickname}
            onChange={(e) => setNickname(e.target.value)}
            placeholder="Nickname FACEIT..."
            className="bg-hud-bg border border-hud-border focus:border-amber-400 focus:outline-none rounded-lg px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 w-44"
          />

          <button
            type="button"
            onClick={handleSyncFaceitMatches}
            disabled={busy}
            className="px-3 py-1.5 rounded-lg bg-orange-500 hover:bg-orange-400 disabled:opacity-50 text-slate-950 font-bold text-xs flex items-center gap-1.5 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} />
            <span>Obter os Meus Jogos FACEIT</span>
          </button>

          <button
            type="button"
            onClick={() => setUseAi((v) => !v)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold border flex items-center gap-1.5 transition ${
              useAi
                ? 'bg-violet-500 text-white border-violet-300'
                : 'bg-hud-bg text-slate-300 border-hud-border hover:border-slate-500'
            }`}
          >
            <Bot className="w-3.5 h-3.5" />
            <span>Coach IA {useAi ? 'ON' : 'OFF'}</span>
          </button>
        </div>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/35 text-amber-200 text-xs font-mono">
          {feedback}
        </div>
      )}

      {/* 3 Main Coaching Cards: BEM / MAL / ONDE MELHORAR */}
      {report && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* O que está BEM */}
          <div className="bg-hud-panel border border-emerald-500/35 rounded-xl p-4 space-y-2.5">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-emerald-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4" /> O que está BEM
            </h3>
            <ul className="space-y-2 text-xs text-slate-200 leading-relaxed">
              {report.strengths_pt.map((item, i) => (
                <li key={i} className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20">
                  {item}
                </li>
              ))}
            </ul>
          </div>

          {/* O que está MAL */}
          <div className="bg-hud-panel border border-rose-500/35 rounded-xl p-4 space-y-2.5">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-rose-400 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4" /> O que está MAL
            </h3>
            <ul className="space-y-2 text-xs text-slate-200 leading-relaxed">
              {report.weaknesses_pt.map((item, i) => (
                <li key={i} className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20">
                  {item}
                </li>
              ))}
            </ul>
          </div>

          {/* Onde Melhorar / Plano de Treino */}
          <div className="bg-hud-panel border border-amber-500/35 rounded-xl p-4 space-y-2.5">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-amber-400 flex items-center gap-2">
              <Target className="w-4 h-4" /> Onde Melhorar (vs Top FACEIT)
            </h3>
            <ul className="space-y-2 text-xs text-slate-200 leading-relaxed">
              {report.action_plan_pt.map((item, i) => (
                <li key={i} className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20">
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* Bottom Grid: Drag & Drop Pro/Personal .dem Analyzer + Recent Matches */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Local .dem Files + Drag & Drop Upload */}
        <div className="bg-hud-panel border border-hud-border rounded-xl p-4 space-y-3">
          <input
            ref={demoInputRef}
            type="file"
            accept=".dem,.gz"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleUploadDemoFile(f);
              e.target.value = '';
            }}
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-200 flex items-center gap-2">
              <FileArchive className="w-4 h-4 text-sky-400" />
              Analisador de Demos (.dem / .dem.gz)
            </h3>

            <a
              href="https://www.hltv.org/results"
              target="_blank"
              rel="noreferrer"
              className="text-[11px] font-semibold text-orange-300 hover:underline inline-flex items-center gap-1"
            >
              <Trophy className="w-3.5 h-3.5" />
              <span>Descarregar Demos Pro (HLTV)</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>

          {/* Mode Toggle: Pro Demo vs Personal Demo */}
          <div className="flex items-center gap-1 bg-hud-bg p-1 rounded-lg border border-hud-border text-xs font-bold">
            <button
              type="button"
              onClick={() => setDemoMode('pro_benchmark')}
              className={`flex-1 py-1.5 rounded-md transition ${
                demoMode === 'pro_benchmark'
                  ? 'bg-orange-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Demo Pro / Top Performer
            </button>
            <button
              type="button"
              onClick={() => setDemoMode('player_profile')}
              className={`flex-1 py-1.5 rounded-md transition ${
                demoMode === 'player_profile'
                  ? 'bg-sky-400 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Minha Demo (Perfil Pessoal)
            </button>
          </div>

          {/* Drag & Drop Upload Box */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDropDemo}
            onClick={() => demoInputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-4 text-center transition ${
              dragOver
                ? 'border-amber-400 bg-amber-500/10'
                : 'border-hud-border hover:border-slate-500 bg-hud-bg/60'
            }`}
          >
            <Upload className="w-5 h-5 mx-auto text-amber-400 mb-1.5" />
            <p className="text-xs font-bold text-slate-100">
              Arrasta uma demo <code className="text-amber-300">.dem</code> ou{' '}
              <code className="text-amber-300">.dem.gz</code> para aqui (ou clica)
            </p>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Sem API key nem verificação FACEIT · Motor nativo <code className="text-slate-200">demoparser2</code> (Rust)
            </p>
          </div>

          {demos.length > 0 && (
            <div className="space-y-2 pt-1">
              {demos.map((d) => (
                <div
                  key={d.filename}
                  className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-hud-bg border border-hud-border"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-mono font-semibold text-slate-100 truncate">
                      {d.filename}
                    </p>
                    <p className="text-[10px] font-mono text-slate-400">{d.size_mb} MB</p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleParseDemo(d.filename, 'pro_benchmark')}
                      className="px-2 py-1 rounded bg-orange-500 hover:bg-orange-400 text-slate-950 font-bold text-[11px] transition"
                    >
                      Analisar Pro
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleParseDemo(d.filename, 'player_profile')}
                      className="px-2 py-1 rounded bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-[11px] transition"
                    >
                      Minha Demo
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Synced Matches */}
        <div className="bg-hud-panel border border-hud-border rounded-xl p-4 space-y-3">
          <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-200">
            Últimos Jogos Sincronizados ({report?.recent_matches.length ?? 0})
          </h3>

          {!report || report.recent_matches.length === 0 ? (
            <p className="text-xs text-slate-400 bg-hud-bg/70 border border-hud-border rounded-lg p-3">
              Ainda sem jogos sincronizados. Coloca o teu nickname acima e carrega em{' '}
              <span className="text-orange-300 font-semibold">Obter os Meus Jogos FACEIT</span> (requer <code className="text-slate-200">FACEIT_API_KEY</code> no <code className="text-slate-200">.env</code>).
            </p>
          ) : (
            <div className="space-y-2">
              {report.recent_matches.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-hud-bg border border-hud-border text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        m.result === 'WIN'
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : 'bg-rose-500/20 text-rose-300'
                      }`}
                    >
                      {m.result}
                    </span>
                    <span className="font-bold text-slate-100 uppercase">{m.map_slug}</span>
                    <span className="font-mono text-slate-300">
                      {m.score_us}-{m.score_them}
                    </span>
                  </div>
                  {m.demo_path && m.demo_path.startsWith('http') && (
                    <a
                      href={m.demo_path}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-300 hover:underline"
                    >
                      <Download className="w-3.5 h-3.5" /> Demo
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
