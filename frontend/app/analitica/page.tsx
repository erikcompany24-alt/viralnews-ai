"use client";
import { Brain, Loader2, RefreshCw } from "lucide-react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Empty, PageHeader, Pending, toast } from "@/components/ui";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";

function Breakdown({ title, rows }: { title: string; rows: any[] }) {
  return (
    <Card title={title}>
      {rows.length === 0 ? <Empty>Sin datos suficientes todavía.</Empty> : (
        <div className="h-56">
          <ResponsiveContainer>
            <BarChart data={rows}>
              <CartesianGrid stroke="#22263a" vertical={false} />
              <XAxis dataKey="key" stroke="#64748b" fontSize={11} />
              <YAxis stroke="#64748b" fontSize={11} />
              <Tooltip contentStyle={{ background: "#0e1018", border: "1px solid #22263a", borderRadius: 12 }}
                formatter={(v: any, n: any) => [n === "avg_views" ? fmtNum(v) : v, n === "avg_views" ? "Vistas medias" : n === "avg_retention" ? "% visto medio" : "Índice"]} />
              <Bar dataKey="avg_views" fill="#7c5cff" radius={[6, 6, 0, 0]} />
              <Bar dataKey="avg_retention" fill="#22d3ee" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

export default function Analitica() {
  const { data: d, reload } = useApi<any>("/analytics", 60000);
  if (!d) return <Loader2 className="animate-spin text-slate-500" />;
  const L = d.learned || {};
  return (
    <div className="space-y-6">
      <PageHeader title="Analítica y optimización" subtitle="Datos reales de YouTube Data API y YouTube Analytics API. La IA ajusta la estrategia con ellos."
        actions={<>
          <button className="btn-ghost" disabled={!d.connected} onClick={async () => { try { await api("/analytics/refresh", { method: "POST" }); toast("Actualizando estadísticas"); } catch (e: any) { toast(e.message, "err"); } }}><RefreshCw size={16} /> Actualizar</button>
          <button className="btn-ghost" onClick={async () => { await api("/analytics/optimize", { method: "POST" }); toast("Optimización recalculada"); reload(); }}><Brain size={16} /> Recalcular aprendizaje</button>
        </>} />
      {!d.connected && <Pending>YouTube pendiente de configuración: conecta el canal en <Link href="/integraciones" className="underline">Integraciones</Link> para ver estadísticas reales.</Pending>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        {[["Vídeos en YouTube", d.totals.videos], ["Vistas", fmtNum(d.totals.views ?? 0)], ["Me gusta", fmtNum(d.totals.likes ?? 0)], ["Comentarios", fmtNum(d.totals.comments ?? 0)], ["Suscriptores ganados", fmtNum(d.totals.subs ?? 0)], ["% visto medio", d.totals.avg_retention != null ? `${d.totals.avg_retention}%` : "—"]].map(([l, x]) => (
          <div key={l as string} className="card p-4"><div className="kpi">{x}</div><div className="text-xs text-slate-400">{l}</div></div>
        ))}
      </div>
      <Card title={<span className="flex items-center gap-2"><Brain size={16} className="text-brand" /> Lo que ha aprendido el sistema</span>}>
        <p className="text-sm text-slate-300">{L.status ?? "Aún sin datos."}</p>
        {L.script_hints && <p className="mt-2 text-sm text-slate-400"><b className="text-slate-300">Guiones:</b> {L.script_hints}</p>}
        {L.editorial_hints && <p className="mt-1 text-sm text-slate-400"><b className="text-slate-300">Temáticas:</b> {L.editorial_hints}</p>}
        {L.best_hours?.length > 0 && <p className="mt-1 text-sm text-slate-400"><b className="text-slate-300">Mejores horas:</b> {L.best_hours.join(", ")} (puedes aplicarlas en Configuración)</p>}
        {L.category_weights && <p className="mt-1 text-xs text-slate-500">Pesos por categoría aplicados a la puntuación viral: {Object.entries(L.category_weights).map(([k, v]) => `${k} ×${v}`).join(" · ")}</p>}
        {L.style_weights && <p className="mt-1 text-xs text-slate-500">Pesos de estilo visual: {Object.entries(L.style_weights).map(([k, v]) => `${k} ×${v}`).join(" · ")}</p>}
        {L.updated_at && <p className="mt-2 text-[11px] text-slate-600">Actualizado {fmtDate(L.updated_at)} con {L.sample_size} vídeos</p>}
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Breakdown title="Rendimiento por temática" rows={d.by_category} />
        <Breakdown title="Rendimiento por hora de publicación" rows={d.by_hour} />
        <Breakdown title="Rendimiento por duración" rows={d.by_duration} />
        <Breakdown title="Rendimiento por tipo de gancho" rows={d.by_hook} />
        <Breakdown title="Rendimiento por estilo visual" rows={d.by_style} />
        <Breakdown title="Rendimiento por voz" rows={d.by_voice} />
      </div>
      <Card title="Vídeos publicados">
        {d.videos.length === 0 ? <Empty>Sin vídeos en YouTube todavía.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full text-left text-xs">
            <thead className="text-slate-500"><tr><th className="py-2">Vídeo</th><th>Publicado</th><th>Vistas</th><th>Me gusta</th><th>Coment.</th><th>% visto</th><th>Vistas con interacción*</th><th>Subs</th></tr></thead>
            <tbody>{d.videos.map((v: any) => (
              <tr key={v.id} className="border-t border-line text-slate-300">
                <td className="max-w-[320px] truncate py-2"><Link href={`/videos/${v.id}`} className="hover:text-brand-2">{v.title}</Link></td>
                <td>{fmtDate(v.published_at || v.scheduled_at)}</td><td>{fmtNum(v.stats?.views)}</td><td>{fmtNum(v.stats?.likes)}</td><td>{fmtNum(v.stats?.comments)}</td>
                <td>{v.stats?.avg_view_percentage != null ? `${v.stats.avg_view_percentage.toFixed(1)}%` : "—"}</td><td>{fmtNum(v.stats?.engaged_views)}</td><td>{fmtNum(v.stats?.subscribers_gained)}</td>
              </tr>))}</tbody>
          </table></div>
        )}
        <p className="mt-3 text-[11px] text-slate-500">* “Vistas con interacción” (engagedViews) es lo más parecido que ofrece la API al porcentaje de “siguen viendo vs. deslizan”; el dato exacto de YouTube Studio no está disponible por API y se muestra “—” si tu cuenta no lo expone.</p>
      </Card>
    </div>
  );
}
