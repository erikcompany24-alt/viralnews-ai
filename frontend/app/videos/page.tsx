"use client";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Empty, PageHeader, Progress, VideoStatus } from "@/components/ui";
import { ago, fmtDate, fmtNum, useApi } from "@/lib/api";

const TABS = [
  { key: "", label: "Todos" },
  { key: "queued,scripting,voice,assets,rendering,qc", label: "En producción" },
  { key: "pending_review,approved", label: "Por revisar" },
  { key: "scheduled,uploading,uploaded", label: "Programados" },
  { key: "published", label: "Publicados" },
  { key: "failed", label: "Errores" },
];

export default function Videos() {
  const [tab, setTab] = useState("");
  const { data } = useApi<any>(`/videos?limit=200${tab ? `&status=${tab}` : ""}`, 6000);
  return (
    <div>
      <PageHeader title="Vídeos" subtitle="Cada Short con su estado, progreso de generación y resultado." />
      <div className="mb-4 flex flex-wrap gap-1 rounded-xl border border-line bg-panel p-1 w-fit">
        {TABS.map((t) => (
          <button key={t.key} onClick={() => setTab(t.key)} className={`rounded-lg px-3 py-1.5 text-xs ${tab === t.key ? "bg-brand/20 text-white" : "text-slate-400 hover:text-white"}`}>
            {t.label} {t.key && data?.counts ? <span className="text-slate-500">{t.key.split(",").reduce((a, k) => a + (data.counts[k] || 0), 0)}</span> : null}
          </button>
        ))}
      </div>
      {!data ? <Loader2 className="animate-spin text-slate-500" /> : data.items.length === 0 ? <Empty>No hay vídeos todavía.</Empty> : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-6">
          {data.items.map((v: any) => (
            <Link key={v.id} href={`/videos/${v.id}`} className="group overflow-hidden rounded-2xl border border-line bg-panel transition hover:border-brand/50 hover:shadow-glow">
              <div className="relative aspect-[9/16] bg-panel2">
                {v.has_thumbnail ? <img src={`/api/videos/${v.id}/thumbnail?t=${encodeURIComponent(v.updated_at)}`} className="h-full w-full object-cover" alt="" />
                  : <div className={`grid h-full place-items-center overflow-hidden p-4 text-center text-xs ${v.status === "failed" ? "text-rose-300" : "text-slate-500"}`}><span className="line-clamp-[12] break-words">{v.status === "failed" && v.error ? v.error : v.stage_detail || "Sin miniatura"}</span></div>}
                <div className="absolute left-2 top-2"><VideoStatus status={v.status} /></div>
                {v.contains_ai_media && <div className="absolute right-2 top-2 rounded bg-black/70 px-1.5 py-0.5 text-[10px] text-amber-300">IA</div>}
                {v.progress < 100 && !["failed", "rejected"].includes(v.status) && <div className="absolute inset-x-2 bottom-2"><Progress value={v.progress} /></div>}
              </div>
              <div className="p-3">
                <div className="line-clamp-2 text-xs font-medium text-slate-200">{v.title}</div>
                <div className="mt-1 text-[11px] text-slate-500">
                  {v.status === "published" ? `Publicado ${fmtDate(v.published_at)}` : v.scheduled_at ? `Programado ${fmtDate(v.scheduled_at)}` : `Creado ${ago(v.created_at)}`}
                  {v.views != null && ` · ${fmtNum(v.views)} vistas`}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
