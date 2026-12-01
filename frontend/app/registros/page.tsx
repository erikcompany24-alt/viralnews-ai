"use client";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Badge, Empty, PageHeader } from "@/components/ui";
import { fmtDate, useApi } from "@/lib/api";

export default function Registros() {
  const [level, setLevel] = useState("");
  const { data } = useApi<any[]>(`/logs?limit=400${level ? `&level=${level}` : ""}`, 10000);
  return (
    <div>
      <PageHeader title="Registros de actividad" subtitle="Todo lo que hace el sistema: rastreos, decisiones de la IA, producción, calidad, publicaciones y errores."
        actions={<select className="input w-48" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="">Todos los niveles</option><option value="error">Errores</option><option value="warning,error">Avisos y errores</option><option value="info">Información</option></select>} />
      {!data ? <Loader2 className="animate-spin" /> : data.length === 0 ? <Empty>Sin registros.</Empty> : (
        <div className="card divide-y divide-line p-0">
          {data.map((l) => (
            <div key={l.id} className="flex flex-col gap-1 px-4 py-3 text-sm sm:flex-row sm:items-start sm:gap-4">
              <div className="w-36 shrink-0 text-xs text-slate-500">{fmtDate(l.ts, { dateStyle: "short", timeStyle: "medium" })}</div>
              <Badge className={l.level === "error" ? "bg-rose-500/20 text-rose-300" : l.level === "warning" ? "bg-amber-500/20 text-amber-300" : "bg-slate-500/20 text-slate-300"}>{l.component}</Badge>
              <div className="flex-1 text-slate-300">{l.message} {l.video_id && <Link className="text-xs text-brand-2" href={`/videos/${l.video_id}`}>vídeo #{l.video_id}</Link>}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
