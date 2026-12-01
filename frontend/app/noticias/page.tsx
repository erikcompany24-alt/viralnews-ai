"use client";
import { CheckCircle2, ExternalLink, Loader2, RefreshCw, Sparkles, TrendingUp, Wand2, XCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Badge, Card, Empty, Modal, PageHeader, Score, StoryStatus, toast } from "@/components/ui";
import { ago, api, fmtDate, useApi } from "@/lib/api";

const TABS = [
  { key: "", label: "Todas" }, { key: "detected", label: "Detectadas" }, { key: "analyzed", label: "Analizadas" },
  { key: "in_production,done", label: "Con vídeo" }, { key: "discarded", label: "Descartadas" },
];

export default function Noticias() {
  const [tab, setTab] = useState("");
  const [cat, setCat] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const qs = new URLSearchParams({ ...(tab && { status: tab }), ...(cat && { category: cat }), ...(q && { q }), limit: "120" }).toString();
  const { data, reload } = useApi<any>(`/stories?${qs}`, 20000);
  const { data: settings } = useApi<any>("/settings");
  const cats: Record<string, string> = settings?.options.categories ?? {};

  const act = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); toast(ok); reload(); } catch (e: any) { toast(e.message, "err"); }
  };

  return (
    <div>
      <PageHeader title="Noticias detectadas" subtitle="Rastreadas en Google News, RSS de medios, GDELT, Google Trends, Reddit y YouTube. Puntuación viral 0-100."
        actions={<>
          <button className="btn-ghost" onClick={() => act(() => api("/crawl", { method: "POST" }), "Rastreo lanzado")}><RefreshCw size={16} /> Rastrear ahora</button>
          <button className="btn-ghost" onClick={() => act(() => api("/analyze", { method: "POST" }), "Análisis IA lanzado")}><Sparkles size={16} /> Analizar con IA</button>
        </>} />
      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center">
        <div className="flex flex-wrap gap-1 rounded-xl border border-line bg-panel p-1">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => setTab(t.key)} className={`rounded-lg px-3 py-1.5 text-xs ${tab === t.key ? "bg-brand/20 text-white" : "text-slate-400 hover:text-white"}`}>
              {t.label} {t.key && data?.counts ? <span className="text-slate-500">{t.key.split(",").reduce((a, k) => a + (data.counts[k] || 0), 0)}</span> : null}
            </button>
          ))}
        </div>
        <select className="input md:w-56" value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="">Todas las categorías</option>
          {Object.entries(cats).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input className="input md:w-72" placeholder="Buscar titular…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {!data ? <Loader2 className="animate-spin text-slate-500" /> : data.items.length === 0 ? <Empty>No hay noticias con estos filtros. Pulsa “Rastrear ahora” o activa la automatización.</Empty> : (
        <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {data.items.map((s: any) => (
            <button key={s.id} onClick={() => setOpen(s.id)} className="card flex gap-3 p-4 text-left transition hover:border-brand/50">
              <Score value={s.score} />
              <div className="min-w-0 flex-1">
                <div className="mb-1 flex flex-wrap items-center gap-1.5">
                  <StoryStatus status={s.status} />
                  <Badge className="bg-panel2 text-slate-400">{cats[s.category] ?? s.category}</Badge>
                  {s.verified ? <Badge className="bg-emerald-500/15 text-emerald-300"><CheckCircle2 size={11} /> Contrastada</Badge>
                    : <Badge className="bg-slate-500/15 text-slate-400">{s.source_count} medio(s)</Badge>}
                  {s.trend_signals > 0 && <Badge className="bg-fuchsia-500/15 text-fuchsia-300"><TrendingUp size={11} /> Tendencia</Badge>}
                </div>
                <div className="line-clamp-2 text-sm font-medium text-slate-100">{s.title}</div>
                <div className="mt-1 text-[11px] text-slate-500">Detectada {ago(s.first_seen)} · {s.source_count} medios · velocidad {Math.round((s.scores.velocity ?? 0) * 100)}%</div>
                {s.discard_reason && <div className="mt-1 line-clamp-1 text-[11px] text-rose-300/80">Descartada: {s.discard_reason}</div>}
              </div>
            </button>
          ))}
        </div>
      )}
      {open && <StoryModal id={open} onClose={() => setOpen(null)} onChange={reload} cats={cats} />}
    </div>
  );
}

const SCORE_LABELS: Record<string, string> = { velocity: "Velocidad de crecimiento", interest: "Interés / cobertura", recency: "Actualidad", emotion: "Impacto emocional", visual: "Potencial visual", virality: "Engagement social" };

function StoryModal({ id, onClose, onChange, cats }: { id: number; onClose: () => void; onChange: () => void; cats: Record<string, string> }) {
  const { data: s, reload } = useApi<any>(`/stories/${id}`);
  const [busy, setBusy] = useState(false);
  const run = async (path: string, ok: string) => {
    setBusy(true);
    try { await api(path, { method: "POST" }); toast(ok); reload(); onChange(); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={s?.title ?? "Cargando…"} wide>
      {!s ? <Loader2 className="animate-spin" /> : (
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="space-y-4 lg:col-span-3">
            <div className="flex flex-wrap gap-2"><StoryStatus status={s.status} /><Badge className="bg-panel2 text-slate-300">{cats[s.category] ?? s.category}</Badge>
              <Badge className="bg-panel2 text-slate-300">Primera publicación: {fmtDate(s.earliest_published)}</Badge></div>
            {s.summary && <p className="text-sm text-slate-300">{s.summary}</p>}
            {s.ai && (
              <div className="rounded-xl border border-brand/30 bg-brand/5 p-4 text-sm">
                <div className="mb-2 flex items-center gap-2 font-medium text-white"><Sparkles size={15} /> Análisis de la IA {s.ai.recommended ? <Badge className="bg-emerald-500/20 text-emerald-300">Recomendada</Badge> : <Badge className="bg-slate-500/20 text-slate-300">No recomendada</Badge>}</div>
                <p className="text-slate-300">{s.ai.reason}</p>
                <p className="mt-2 text-slate-400"><b>Enfoque:</b> {s.ai.angle} · <b>Tono:</b> {s.ai.tone}</p>
                <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
                  {s.ai.is_rumor && <Badge className="bg-rose-500/20 text-rose-300">Rumor</Badge>}
                  {!s.ai.is_current && <Badge className="bg-rose-500/20 text-rose-300">No es actual</Badge>}
                  <Badge className="bg-panel2">Fiabilidad {s.ai.reliability}/10</Badge><Badge className="bg-panel2">Viralidad {s.ai.viral_potential}/10</Badge>
                </div>
              </div>
            )}
            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Fuentes originales ({s.items.length})</h4>
              <ul className="space-y-2">
                {s.items.map((i: any) => (
                  <li key={i.id} className="rounded-xl border border-line bg-panel2 p-3">
                    <a href={i.url} target="_blank" rel="noreferrer" className="flex items-start justify-between gap-2 text-sm text-slate-200 hover:text-brand-2">
                      <span>{i.title}</span><ExternalLink size={14} className="mt-1 shrink-0" /></a>
                    <div className="mt-1 text-[11px] text-slate-500">{i.is_signal ? "Señal de tendencia" : "Medio"} · {i.source} · {fmtDate(i.published_at)}</div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <div className="space-y-4 lg:col-span-2">
            <Card title="Puntuación viral">
              <div className="mb-3 text-4xl font-semibold text-white">{Math.round(s.score)}<span className="text-base text-slate-500">/100</span></div>
              {Object.entries(SCORE_LABELS).map(([k, l]) => (
                <div key={k} className="mb-2">
                  <div className="flex justify-between text-xs text-slate-400"><span>{l}</span><span>{Math.round((s.scores[k] ?? 0) * 100)}%</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-line"><div className="h-full rounded-full bg-gradient-to-r from-brand to-brand-2" style={{ width: `${(s.scores[k] ?? 0) * 100}%` }} /></div>
                </div>
              ))}
              {s.scores.category_multiplier && <div className="mt-2 text-[11px] text-slate-500">Multiplicador de categoría ×{s.scores.category_multiplier}</div>}
            </Card>
            <div className="flex flex-col gap-2">
              {s.video_ids.length > 0 && s.video_ids.map((v: number) => <Link key={v} href={`/videos/${v}`} className="btn-ghost">Ver vídeo #{v}</Link>)}
              {(s.status !== "in_production" || s.video_ids.length === 0) && (
                <button className="btn-primary" disabled={busy} onClick={() => run(`/stories/${s.id}/produce`, "Vídeo en producción")}><Wand2 size={16} /> Crear vídeo de esta noticia</button>
              )}
              {s.status === "discarded" ? <button className="btn-ghost" disabled={busy} onClick={() => run(`/stories/${s.id}/restore`, "Noticia restaurada")}>Restaurar</button>
                : <button className="btn-ghost" disabled={busy} onClick={() => run(`/stories/${s.id}/discard`, "Noticia descartada")}><XCircle size={16} /> Descartar</button>}
              {!s.verified && <p className="text-[11px] text-amber-300">Aún no está contrastada con suficientes medios. Si la produces manualmente, el control de calidad la marcará para revisión.</p>}
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
}
