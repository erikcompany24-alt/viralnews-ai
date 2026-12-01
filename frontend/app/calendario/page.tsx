"use client";
import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { PageHeader } from "@/components/ui";
import { useApi } from "@/lib/api";

const DAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
const color = (s: string) => s === "published" ? "bg-emerald-500/20 text-emerald-200 border-emerald-500/30" : s === "failed" ? "bg-rose-500/20 text-rose-200 border-rose-500/30" : "bg-cyan-500/15 text-cyan-200 border-cyan-500/30";

export default function Calendario() {
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const start = new Date(month); start.setDate(1 - ((month.getDay() + 6) % 7));
  const end = new Date(start); end.setDate(start.getDate() + 42);
  const { data } = useApi<any>(`/calendar?start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(end.toISOString())}`, 30000);
  const byDay = useMemo(() => {
    const m: Record<string, { videos: any[]; free: string[] }> = {};
    const key = (d: Date) => d.toLocaleDateString("es-ES");
    data?.videos.forEach((v: any) => { const d = new Date(v.published_at || v.scheduled_at); (m[key(d)] ??= { videos: [], free: [] }).videos.push(v); });
    data?.free_slots.forEach((s: string) => { const d = new Date(s); (m[key(d)] ??= { videos: [], free: [] }).free.push(s); });
    return m;
  }, [data]);
  const cells = Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d; });
  const today = new Date().toLocaleDateString("es-ES");
  const t = (s: string) => new Date(s).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  return (
    <div>
      <PageHeader title="Calendario de publicaciones" subtitle={data ? `Horarios diarios: ${data.daily_times.join(" · ")} (cámbialos en Configuración)` : ""}
        actions={<div className="flex items-center gap-2">
          <button className="btn-ghost px-2" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft size={16} /></button>
          <div className="min-w-[160px] text-center text-sm font-medium capitalize text-white">{month.toLocaleDateString("es-ES", { month: "long", year: "numeric" })}</div>
          <button className="btn-ghost px-2" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight size={16} /></button>
        </div>} />
      <div className="overflow-x-auto">
        <div className="grid min-w-[840px] grid-cols-7 gap-2">
          {DAYS.map((d) => <div key={d} className="px-2 text-xs font-medium uppercase text-slate-500">{d}</div>)}
          {cells.map((d) => {
            const k = d.toLocaleDateString("es-ES");
            const items = byDay[k];
            const inMonth = d.getMonth() === month.getMonth();
            return (
              <div key={k} className={`min-h-[120px] rounded-xl border p-2 ${k === today ? "border-brand/60 bg-brand/5" : "border-line bg-panel/70"} ${inMonth ? "" : "opacity-40"}`}>
                <div className="mb-1 text-xs text-slate-400">{d.getDate()}</div>
                <div className="space-y-1">
                  {items?.videos.sort((a, b) => +new Date(a.scheduled_at || a.published_at) - +new Date(b.scheduled_at || b.published_at)).map((v) => (
                    <Link key={v.id} href={`/videos/${v.id}`} className={`block truncate rounded-md border px-1.5 py-1 text-[11px] ${color(v.status)}`}>
                      {t(v.published_at || v.scheduled_at)} {v.title}
                    </Link>
                  ))}
                  {items?.free.map((s) => <div key={s} className="rounded-md border border-dashed border-line px-1.5 py-1 text-[11px] text-slate-500">{t(s)} libre</div>)}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <div className="mt-4 flex gap-4 text-xs text-slate-400">
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full bg-cyan-400" />Programado</span>
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full bg-emerald-400" />Publicado</span>
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full border border-slate-500" />Hueco libre</span>
      </div>
    </div>
  );
}
