"use client";
import { AlertTriangle, CalendarClock, Check, CheckCircle2, ExternalLink, Loader2, RotateCcw, Save, Send, Trash2, X, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge, Card, Pending, Progress, VideoStatus, toast } from "@/components/ui";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";

const ROLE: Record<string, string> = { hook: "Gancho", context: "Contexto", development: "Desarrollo", twist: "Giro / dato", closing: "Cierre" };

export default function VideoDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: v, reload } = useApi<any>(`/videos/${id}`, 5000);
  const [edit, setEdit] = useState<any>(null);
  const [when, setWhen] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (v && !edit) setEdit({ title: v.title, description: v.description, hashtags: (v.hashtags || []).join(" "), segments: v.script?.segments?.map((s: any) => ({ narration: s.narration, on_screen_text: s.on_screen_text })) });
  }, [v, edit]);
  if (!v || !edit) return <Loader2 className="animate-spin text-slate-500" />;
  const locked = ["uploading", "uploaded", "published"].includes(v.status);
  const run = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true);
    try { await fn(); toast(ok); reload(); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  const save = () => run(() => api(`/videos/${v.id}`, { method: "PATCH", json: { title: edit.title, description: edit.description, hashtags: edit.hashtags.split(/\s+/).filter(Boolean), segments: edit.segments } }), "Cambios guardados");
  const regen = (from_step: string) => run(() => api(`/videos/${v.id}/regenerate`, { method: "POST", json: { from_step } }), "Regenerando vídeo");
  const approve = () => run(() => api(`/videos/${v.id}/approve`, { method: "POST", json: { scheduled_at: when || null } }), "Vídeo aprobado y programado");
  const reject = () => confirm(v.youtube_video_id ? "¿Rechazar este vídeo? Se borrará de YouTube y de la app, y no se puede deshacer." : "¿Rechazar este vídeo? Se eliminará de la app y la noticia no se volverá a usar.")
    && run(async () => { await api(`/videos/${v.id}/reject`, { method: "POST" }); router.push("/videos"); }, "Vídeo rechazado y eliminado");
  const qc = v.qc_report;
  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <Link href="/videos" className="text-xs text-slate-500 hover:text-slate-300">← Vídeos</Link>
          <h1 className="mt-1 text-2xl font-semibold text-white">{v.title || v.story_title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <VideoStatus status={v.status} /> <span>#{v.id}</span> <span>· {v.duration ? `${v.duration.toFixed(1)} s` : `objetivo ${v.target_duration} s`}</span>
            {v.style && <span>· estilo {v.style}</span>} {v.voice?.provider && <span>· voz {v.voice.provider}/{v.voice.gender}</span>}
            {v.contains_ai_media && <Badge className="bg-amber-500/15 text-amber-300">Contiene recreaciones IA (etiquetadas)</Badge>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {v.youtube_video_id && <a className="btn-ghost" target="_blank" rel="noreferrer" href={`https://youtube.com/shorts/${v.youtube_video_id}`}><ExternalLink size={16} /> Ver en YouTube</a>}
          {locked && v.status !== "uploading" && <button className="btn-ghost text-rose-300" disabled={busy} onClick={reject}><XCircle size={16} /> Rechazar y borrar de YouTube</button>}
          {!locked && <button className="btn-danger" disabled={busy} onClick={() => confirm("¿Eliminar este vídeo y sus archivos?") && run(async () => { await api(`/videos/${v.id}`, { method: "DELETE" }); router.push("/videos"); }, "Vídeo eliminado")}><Trash2 size={16} /></button>}
        </div>
      </div>
      {v.progress < 100 && !["failed", "rejected"].includes(v.status) && <Card><div className="mb-2 text-sm text-slate-300">{v.stage_detail}</div><Progress value={v.progress} /></Card>}
      {v.error && <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"><AlertTriangle size={16} className="mr-2 inline" />{v.error}</div>}

      <div className="grid gap-6 xl:grid-cols-[380px,1fr]">
        <div className="space-y-4">
          <div className="overflow-hidden rounded-2xl border border-line bg-black">
            {v.has_file ? <video key={v.updated_at} src={`/api/videos/${v.id}/file`} controls playsInline className="aspect-[9/16] w-full" poster={v.has_thumbnail ? `/api/videos/${v.id}/thumbnail` : undefined} />
              : <div className="grid aspect-[9/16] place-items-center text-sm text-slate-500">El vídeo aún no está renderizado</div>}
          </div>
          {!locked && v.has_file && (
            <Card title="Publicación">
              <label className="label">Fecha y hora (vacío = siguiente hueco libre)</label>
              <input type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} />
              <div className="mt-3 grid gap-2">
                <button className="btn-primary" disabled={busy} onClick={approve}><CalendarClock size={16} /> {v.status === "scheduled" ? "Reprogramar" : "Aprobar y programar"}</button>
                <button className="btn-ghost" disabled={busy} onClick={() => confirm("¿Subir y publicar ahora en YouTube?") && run(() => api(`/videos/${v.id}/publish-now`, { method: "POST" }), "Subida iniciada")}><Send size={16} /> Publicar ahora</button>
                {v.status === "scheduled" && <button className="btn-ghost" disabled={busy} onClick={() => run(() => api(`/videos/${v.id}/unschedule`, { method: "POST" }), "Desprogramado")}><X size={16} /> Desprogramar</button>}
                <button className="btn-ghost text-rose-300" disabled={busy} onClick={reject}><XCircle size={16} /> Rechazar</button>
              </div>
              {v.scheduled_at && <p className="mt-3 text-xs text-cyan-300">Programado para {fmtDate(v.scheduled_at, { dateStyle: "full", timeStyle: "short" })}</p>}
            </Card>
          )}
          {!locked && (
            <Card title="Regenerar">
              <div className="grid grid-cols-2 gap-2">
                <button className="btn-ghost" disabled={busy} onClick={() => regen("script")}><RotateCcw size={14} /> Guion</button>
                <button className="btn-ghost" disabled={busy} onClick={() => regen("voice")}><RotateCcw size={14} /> Voz</button>
                <button className="btn-ghost" disabled={busy} onClick={() => regen("assets")}><RotateCcw size={14} /> Imágenes</button>
                <button className="btn-ghost" disabled={busy} onClick={() => regen("render")}><RotateCcw size={14} /> Montaje</button>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">Tras editar el guion abajo, guarda y pulsa “Voz” para volver a narrar y montar.</p>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          {qc && (
            <Card title={<span className="flex items-center gap-2">Control de calidad {qc.passed ? <Badge className="bg-emerald-500/20 text-emerald-300">Superado</Badge> : <Badge className="bg-rose-500/20 text-rose-300">Requiere revisión</Badge>}</span>}>
              <ul className="grid gap-2 md:grid-cols-2">
                {qc.checks.map((c: any) => (
                  <li key={c.key} className="flex items-start gap-2 text-xs">
                    {c.ok ? <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-emerald-400" /> : c.severity === "warning" ? <AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-400" /> : <XCircle size={14} className="mt-0.5 shrink-0 text-rose-400" />}
                    <span className="text-slate-300">{c.message}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          <Card title="Título, descripción y hashtags" action={!locked && <button className="btn-ghost py-1.5" onClick={save} disabled={busy}><Save size={14} /> Guardar</button>}>
            <label className="label">Título ({edit.title.length}/100)</label>
            <input className="input" value={edit.title} disabled={locked} onChange={(e) => setEdit({ ...edit, title: e.target.value })} />
            <label className="label mt-3">Descripción</label>
            <textarea className="input min-h-[90px]" value={edit.description} disabled={locked} onChange={(e) => setEdit({ ...edit, description: e.target.value })} />
            <label className="label mt-3">Hashtags</label>
            <input className="input" value={edit.hashtags} disabled={locked} onChange={(e) => setEdit({ ...edit, hashtags: e.target.value })} />
            <p className="mt-2 text-[11px] text-slate-500">Al publicar se añaden automáticamente las fuentes, los créditos de imágenes/música y el aviso de recreaciones IA.</p>
          </Card>
          {v.script ? (
            <Card title={`Guion (gancho: ${v.script.hook_style?.replace("_", " ")} · tono ${v.script.tone})`} action={!locked && <button className="btn-ghost py-1.5" onClick={save} disabled={busy}><Save size={14} /> Guardar</button>}>
              <div className="space-y-3">
                {v.script.segments.map((s: any, i: number) => {
                  const asset = v.assets.find((a: any) => a.scene_index === i) ;
                  return (
                    <div key={i} className="rounded-xl border border-line bg-panel2 p-3">
                      <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px]">
                        <Badge className="bg-brand/20 text-violet-200">{ROLE[s.role] ?? s.role}</Badge>
                        <span className="text-slate-500">Visual: {s.visual.type} · “{s.visual.search_query_en || s.visual.graphic_value}”</span>
                      </div>
                      <textarea className="input min-h-[60px]" disabled={locked} value={edit.segments[i].narration}
                        onChange={(e) => { const segs = [...edit.segments]; segs[i] = { ...segs[i], narration: e.target.value }; setEdit({ ...edit, segments: segs }); }} />
                      <input className="input mt-2" disabled={locked} value={edit.segments[i].on_screen_text}
                        onChange={(e) => { const segs = [...edit.segments]; segs[i] = { ...segs[i], on_screen_text: e.target.value }; setEdit({ ...edit, segments: segs }); }} />
                      {asset && null}
                    </div>
                  );
                })}
              </div>
              {v.script_review && (
                <div className="mt-4 rounded-xl border border-line p-3 text-xs text-slate-400">
                  <b className="text-slate-300">Revisión automática del guion:</b> hechos {v.script_review.factual_ok ? "✔" : "✘"} · lengua {v.script_review.language_ok ? "✔" : "✘"} · título {v.script_review.title_coherent ? "✔" : "✘"} · fuerza del gancho {v.script_review.hook_strength}/10
                  {v.script_review.issues?.length > 0 && <ul className="mt-1 list-disc pl-4">{v.script_review.issues.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>}
                </div>
              )}
            </Card>
          ) : <Pending>Guion aún no generado.</Pending>}
          <Card title={`Recursos visuales y licencias (${v.assets.length})`}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-500"><tr><th className="py-2">Escena</th><th>Tipo</th><th>Origen</th><th>Autor</th><th>Licencia</th></tr></thead>
                <tbody>
                  {v.assets.map((a: any) => (
                    <tr key={a.id} className="border-t border-line text-slate-300">
                      <td className="py-2">{a.scene_index + 1}</td>
                      <td>{a.kind}{a.is_ai && <Badge className="ml-1 bg-amber-500/20 text-amber-300">IA</Badge>}</td>
                      <td>{a.source_url ? <a className="text-brand-2 hover:underline" href={a.source_url} target="_blank" rel="noreferrer">{a.provider}</a> : a.provider}</td>
                      <td>{a.author || "—"}</td>
                      <td>{a.license_url ? <a className="hover:underline" href={a.license_url} target="_blank" rel="noreferrer">{a.license}</a> : a.license}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          {v.story && (
            <Card title="Noticia y fuentes originales">
              <div className="mb-2 text-sm text-white">{v.story.title}</div>
              <ul className="space-y-1">
                {v.story.items.filter((i: any) => !i.is_signal).map((i: any) => (
                  <li key={i.id}><a href={i.url} target="_blank" rel="noreferrer" className="text-xs text-brand-2 hover:underline">{i.source}: {i.title}</a></li>
                ))}
              </ul>
            </Card>
          )}
          {v.stats?.length > 0 && (
            <Card title="Rendimiento en YouTube">
              {(() => { const s = v.stats[v.stats.length - 1]; return (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-center">
                  {[["Vistas", fmtNum(s.views)], ["Me gusta", fmtNum(s.likes)], ["Comentarios", fmtNum(s.comments)], ["% visto medio", s.avg_view_percentage != null ? `${s.avg_view_percentage.toFixed(1)}%` : "—"], ["Suscriptores", fmtNum(s.subscribers_gained)]].map(([l, x]) => (
                    <div key={l as string} className="rounded-xl bg-panel2 p-3"><div className="text-lg font-semibold text-white">{x}</div><div className="text-[11px] text-slate-400">{l}</div></div>
                  ))}
                </div>); })()}
            </Card>
          )}
        </div>
      </div>
      <Check className="hidden" />
    </div>
  );
}
