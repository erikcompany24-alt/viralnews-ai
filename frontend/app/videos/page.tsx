"use client";
import { Check, CheckSquare, Loader2, Square, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Empty, Modal, PageHeader, Progress, VideoStatus, toast } from "@/components/ui";
import { ago, api, fmtDate, fmtNum, useApi } from "@/lib/api";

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
  const { data, reload } = useApi<any>(`/videos?limit=200${tab ? `&status=${tab}` : ""}`, 6000);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [fromYoutube, setFromYoutube] = useState(false);
  const [busy, setBusy] = useState(false);

  const items: any[] = data?.items || [];
  // Al cambiar de pestaña se limpia la selección; si un vídeo desaparece de la lista, deja de estar seleccionado.
  useEffect(() => setSelected(new Set()), [tab]);
  useEffect(() => {
    if (!data) return;
    const visible = new Set(items.map((v) => v.id));
    setSelected((s) => { const n = new Set([...s].filter((id) => visible.has(id))); return n.size === s.size ? s : n; });
  }, [data]);

  const selecting = selected.size > 0;
  const allSelected = items.length > 0 && selected.size === items.length;
  const chosen = useMemo(() => items.filter((v) => selected.has(v.id)), [items, selected]);
  const onYoutube = chosen.filter((v) => v.youtube_video_id && v.status !== "uploading");
  const uploading = chosen.filter((v) => v.status === "uploading");
  const willDelete = chosen.length - uploading.length - (fromYoutube ? 0 : onYoutube.length);

  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(items.map((v) => v.id)));
  const openConfirm = () => { setFromYoutube(false); setConfirmOpen(true); };

  const doDelete = async () => {
    setBusy(true);
    try {
      const r = await api<any>("/videos/bulk-delete", { method: "POST", json: { ids: [...selected], from_youtube: fromYoutube } });
      const parts = [`${r.deleted.length} vídeo(s) eliminado(s)`];
      if (r.skipped.length) parts.push(`${r.skipped.length} sin tocar`);
      if (r.errors.length) parts.push(`${r.errors.length} con error: ${r.errors[0].reason}`);
      toast(parts.join(" · "), r.errors.length ? "err" : "ok");
      setSelected(new Set());
      setConfirmOpen(false);
      reload();
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader title="Vídeos" subtitle="Cada Short con su estado, progreso de generación y resultado." />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-xl border border-line bg-panel p-1 w-fit">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => setTab(t.key)} className={`rounded-lg px-3 py-1.5 text-xs ${tab === t.key ? "bg-brand/20 text-white" : "text-slate-400 hover:text-white"}`}>
              {t.label} {t.key && data?.counts ? <span className="text-slate-500">{t.key.split(",").reduce((a, k) => a + (data.counts[k] || 0), 0)}</span> : null}
            </button>
          ))}
        </div>
        {items.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <button className="btn-ghost !px-3 !py-1.5 text-xs" onClick={toggleAll}>
              {allSelected ? <CheckSquare size={14} /> : <Square size={14} />} {allSelected ? "Quitar selección" : `Seleccionar todos (${items.length})`}
            </button>
            {selecting && !allSelected && (
              <button className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => setSelected(new Set())}><X size={14} /> Quitar selección</button>
            )}
            {selecting && (
              <button className="btn-danger !px-3 !py-1.5 text-xs" onClick={openConfirm}><Trash2 size={14} /> Eliminar {selected.size}</button>
            )}
          </div>
        )}
      </div>
      {selecting && <p className="mb-3 text-xs text-slate-400">{selected.size} seleccionado(s). Pulsa en los vídeos para marcarlos o desmarcarlos.</p>}
      {!data ? <Loader2 className="animate-spin text-slate-500" /> : items.length === 0 ? <Empty>No hay vídeos todavía.</Empty> : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-6">
          {items.map((v: any) => {
            const isSel = selected.has(v.id);
            return (
              <Link key={v.id} href={`/videos/${v.id}`}
                onClick={(e) => { if (selecting) { e.preventDefault(); toggle(v.id); } }}
                className={`group overflow-hidden rounded-2xl border bg-panel transition hover:shadow-glow ${isSel ? "border-rose-500 ring-2 ring-rose-500/60" : "border-line hover:border-brand/50"}`}>
                <div className="relative aspect-[9/16] bg-panel2">
                  {v.has_thumbnail ? <img src={`/api/videos/${v.id}/thumbnail?t=${encodeURIComponent(v.updated_at)}`} className={`h-full w-full object-cover ${isSel ? "opacity-70" : ""}`} alt="" />
                    : <div className={`grid h-full place-items-center overflow-hidden p-4 text-center text-xs ${v.status === "failed" ? "text-rose-300" : "text-slate-500"}`}><span className="line-clamp-[12] break-words">{v.status === "failed" && v.error ? v.error : v.stage_detail || "Sin miniatura"}</span></div>}
                  <div className="absolute left-2 top-2"><VideoStatus status={v.status} /></div>
                  <button type="button" aria-label={isSel ? "Quitar de la selección" : "Seleccionar"}
                    onClick={(e) => { e.preventDefault(); e.stopPropagation(); toggle(v.id); }}
                    className={`absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-md border transition ${isSel ? "border-rose-500 bg-rose-600 text-white" : "border-white/60 bg-black/60 text-transparent hover:text-white/70"} ${selecting || isSel ? "" : "sm:opacity-0 sm:group-hover:opacity-100"}`}>
                    <Check size={14} />
                  </button>
                  {v.contains_ai_media && <div className="absolute right-10 top-2.5 rounded bg-black/70 px-1.5 py-0.5 text-[10px] text-amber-300">IA</div>}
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
            );
          })}
        </div>
      )}

      <Modal open={confirmOpen} onClose={() => !busy && setConfirmOpen(false)} title={`¿Eliminar ${chosen.length} vídeo(s)?`}>
        <div className="space-y-3 text-sm text-slate-300">
          <p>Se borrarán de la app junto con sus archivos. Esto no se puede deshacer.</p>
          {onYoutube.length > 0 && (
            <label className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-amber-100">
              <input type="checkbox" className="mt-0.5" checked={fromYoutube} onChange={(e) => setFromYoutube(e.target.checked)} />
              <span>
                {onYoutube.length} ya {onYoutube.length === 1 ? "está subido" : "están subidos"} a YouTube. Marca esta casilla para {onYoutube.length === 1 ? "borrarlo" : "borrarlos"} <b>también de YouTube</b>.
                Si no la marcas, {onYoutube.length === 1 ? "se queda" : "se quedan"} como {onYoutube.length === 1 ? "está" : "están"}.
              </span>
            </label>
          )}
          {uploading.length > 0 && <p className="text-xs text-slate-400">{uploading.length} se {uploading.length === 1 ? "está" : "están"} subiendo ahora mismo y no se tocará{uploading.length === 1 ? "" : "n"}.</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" disabled={busy} onClick={() => setConfirmOpen(false)}>Cancelar</button>
            <button className="btn-danger" disabled={busy || willDelete <= 0} onClick={doDelete}>
              {busy ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />} Eliminar {Math.max(willDelete, 0)}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
