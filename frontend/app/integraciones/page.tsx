"use client";
import { CheckCircle2, CircleDashed, Loader2, Youtube } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, PageHeader, Pending, Progress, toast } from "@/components/ui";
import { api, useApi } from "@/lib/api";

export default function Integraciones() {
  const { data, reload } = useApi<any>("/integrations", 30000);
  const [testing, setTesting] = useState<string | null>(null);
  useEffect(() => {
    const p = new URLSearchParams(location.search);
    if (p.get("youtube") === "ok") toast("Canal de YouTube conectado");
    if (p.get("youtube") === "error") toast(`No se pudo conectar YouTube (${p.get("reason")})`, "err");
  }, []);
  if (!data) return <Loader2 className="animate-spin text-slate-500" />;
  const yt = data.youtube;
  const connect = async () => { try { const r = await api("/youtube/connect"); location.href = r.url; } catch (e: any) { toast(e.message, "err"); } };
  const test = async (key: string) => {
    setTesting(key);
    try { const r = await api(`/integrations/${key}/test`, { method: "POST" });
      if (r.ok === true) toast(r.voices ? `OK. Voces: ${r.voices.slice(0, 6).map((v: any) => `${v.name} (${v.id})`).join(", ")}` : "Conexión correcta");
      else if (r.ok === false) toast(r.error, "err"); else toast(r.message);
    } finally { setTesting(null); }
  };
  const oauth = data.items.find((i: any) => i.key === "youtube_oauth");
  return (
    <div className="space-y-6">
      <PageHeader title="Integraciones" subtitle="Las claves se configuran como variables de entorno en el servidor (archivo .env). Aquí ves su estado real." />
      <Card title={<span className="flex items-center gap-2"><Youtube size={18} className="text-rose-500" /> Canal de YouTube</span>}>
        {!oauth.configured ? (
          <Pending>Pendiente de configuración: define YOUTUBE_CLIENT_ID y YOUTUBE_CLIENT_SECRET (guía en docs/API_KEYS.md). URI de redirección autorizada que debes registrar en Google Cloud: <code className="text-amber-100">{yt.redirect_uri}</code></Pending>
        ) : yt.connected ? (
          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
            <div><div className="flex items-center gap-2 text-white"><CheckCircle2 size={16} className="text-emerald-400" /> {yt.channel}</div><div className="text-xs text-slate-500">{yt.channel_id}</div></div>
            <div className="w-full max-w-sm">
              <div className="flex justify-between text-xs text-slate-400"><span>Cuota de API hoy</span><span>{yt.quota_used.toLocaleString("es-ES")} / {yt.quota_limit.toLocaleString("es-ES")}</span></div>
              <Progress value={(yt.quota_used / yt.quota_limit) * 100} className="mt-1" />
              <div className="mt-1 text-[11px] text-slate-500">Subidas posibles hoy: {yt.uploads_left_today}</div>
            </div>
            <div className="flex gap-2"><button className="btn-ghost" onClick={() => test("youtube_oauth")}>Probar</button>
              <button className="btn-ghost text-rose-300" onClick={async () => { await api("/youtube/disconnect", { method: "POST" }); reload(); }}>Desconectar</button></div>
          </div>
        ) : (
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <p className="text-sm text-slate-400">Credenciales OAuth listas. Conecta el canal donde se publicarán los Shorts.</p>
            <button className="btn-primary" onClick={connect}><Youtube size={16} /> Conectar mi canal de YouTube</button>
          </div>
        )}
      </Card>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {data.items.filter((i: any) => i.key !== "youtube_oauth").map((i: any) => (
          <div key={i.key} className="card p-4">
            <div className="flex items-start justify-between gap-2">
              <div className="font-medium text-white">{i.name}</div>
              {i.configured ? <Badge className="bg-emerald-500/15 text-emerald-300"><CheckCircle2 size={11} /> Configurada</Badge> : <Badge className="bg-amber-500/15 text-amber-300"><CircleDashed size={11} /> Pendiente de configuración</Badge>}
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {i.required && <Badge className="bg-rose-500/15 text-rose-300">Imprescindible</Badge>}
              <Badge className={i.paid ? "bg-panel2 text-slate-300" : "bg-emerald-500/10 text-emerald-300"}>{i.paid ? "De pago" : "Gratis"}</Badge>
            </div>
            {i.detail && <p className="mt-2 text-xs text-slate-400">{i.detail}</p>}
            {i.env.length > 0 && <p className="mt-2 font-mono text-[11px] text-slate-500">{i.env.join(", ")}</p>}
            {i.configured && ["anthropic", "pexels", "tts_elevenlabs", "tts_openai", "ai_images"].includes(i.key) && (
              <button className="btn-ghost mt-3 py-1.5 text-xs" disabled={testing === i.key} onClick={() => test(i.key)}>{testing === i.key ? "Probando…" : "Probar conexión"}</button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
