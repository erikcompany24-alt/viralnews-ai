"use client";
import { CheckCircle2, CircleDashed, Copy, ExternalLink, KeyRound, Loader2, Youtube } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, PageHeader, Progress, toast } from "@/components/ui";
import { api, useApi } from "@/lib/api";

const GROUPS: { title: string; desc: string; keys: string[] }[] = [
  { title: "Inteligencia artificial (imprescindible · gratis con Gemini)", desc: "Elige las noticias, escribe y revisa los guiones. Con la clave gratuita de Gemini basta; Groq (también gratis) entra solo si Gemini llega a su límite. Claude es opcional y de pago.", keys: ["gemini_api_key", "groq_api_key", "anthropic_api_key", "llm_provider", "gemini_model", "groq_model", "llm_model", "llm_model_fast"] },
  { title: "Imágenes y vídeos con licencia (gratis)", desc: "Con al menos Pexels los vídeos tendrán fotos y clips reales.", keys: ["pexels_api_key", "pixabay_api_key", "unsplash_access_key"] },
  { title: "Voz e imágenes IA (opcional, de pago)", desc: "Sin esto se usa la voz gratuita Edge TTS y gráficos propios.", keys: ["elevenlabs_api_key", "openai_api_key"] },
  { title: "Más fuentes de noticias (opcional)", desc: "Google News, medios, Trends y GDELT ya funcionan sin clave.", keys: ["youtube_api_key", "reddit_client_id", "reddit_client_secret", "newsapi_key"] },
  { title: "Almacenamiento cloud (opcional)", desc: "Copia de los vídeos en S3 / Cloudflare R2.", keys: ["s3_bucket", "s3_endpoint_url", "s3_access_key_id", "s3_secret_access_key"] },
];

function copy(text: string) { navigator.clipboard.writeText(text); toast("Copiado"); }

function SecretField({ item, onSaved }: { item: any; onSaved: (d: any) => void }) {
  const [v, setV] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (value: string | null) => {
    setBusy(true);
    try { onSaved(await api("/secrets", { method: "PUT", json: { [item.key]: value } })); setV(""); toast(value ? "Guardado" : "Eliminado"); }
    catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-line bg-panel2 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="text-sm text-slate-200">{item.label}</span>
        {item.set ? <Badge className="bg-emerald-500/15 text-emerald-300"><CheckCircle2 size={11} /> {item.value}</Badge> : <Badge className="bg-amber-500/15 text-amber-300"><CircleDashed size={11} /> Pendiente</Badge>}
      </div>
      <div className="flex gap-2">
        <input className="input" type={item.secret ? "password" : "text"} placeholder={item.set ? "Pegar un valor nuevo para cambiarlo" : "Pega aquí el valor"} value={v} onChange={(e) => setV(e.target.value)} />
        <button className="btn-primary px-3" disabled={busy || !v} onClick={() => save(v)}>Guardar</button>
      </div>
      <div className="mt-2 flex items-center justify-between text-[11px]">
        {item.link ? <a className="inline-flex items-center gap-1 text-brand-2 hover:underline" href={item.link} target="_blank" rel="noreferrer">Conseguirla <ExternalLink size={11} /></a> : <span />}
        {item.source === "panel" && <button className="text-slate-500 hover:text-rose-300" onClick={() => save(null)}>Quitar</button>}
      </div>
    </div>
  );
}

export default function Integraciones() {
  const { data, reload } = useApi<any>("/integrations", 30000);
  const { data: secrets, setData: setSecrets } = useApi<any[]>("/secrets");
  const [testing, setTesting] = useState<string | null>(null);
  useEffect(() => {
    const p = new URLSearchParams(location.search);
    if (p.get("youtube") === "ok") toast("Canal de YouTube conectado");
    if (p.get("youtube") === "error") toast(`No se pudo conectar YouTube (${p.get("reason")})`, "err");
  }, []);
  if (!data || !secrets) return <Loader2 className="animate-spin text-slate-500" />;
  const yt = data.youtube;
  const byKey = Object.fromEntries(secrets.map((s) => [s.key, s]));
  const saved = (d: any) => { setSecrets(d); reload(); };
  const connect = async () => { try { const r = await api("/youtube/connect"); location.href = r.url; } catch (e: any) { toast(e.message, "err"); } };
  const test = async (key: string) => {
    setTesting(key);
    try { const r = await api(`/integrations/${key}/test`, { method: "POST" });
      if (r.ok === true) toast(r.voices ? `OK. Voces: ${r.voices.slice(0, 6).map((v: any) => `${v.name} (${v.id})`).join(", ")}` : "Conexión correcta");
      else if (r.ok === false) toast(r.error, "err"); else toast(r.message);
    } finally { setTesting(null); }
  };
  const oauthReady = data.items.find((i: any) => i.key === "youtube_oauth").configured;
  return (
    <div className="space-y-6">
      <PageHeader title="Integraciones" subtitle="Pega aquí tus claves. Se guardan cifradas y se aplican al momento, sin reiniciar nada." />

      <section id="youtube" className="card">
        <h2 className="mb-4 flex items-center gap-2 font-semibold text-white"><Youtube size={18} className="text-rose-500" /> Canal de YouTube</h2>
        {yt.connected ? (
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
          <div className="grid gap-6 lg:grid-cols-2">
            <ol className="space-y-3 text-sm text-slate-300">
              <li><b className="text-white">1.</b> Entra en <a className="text-brand-2 underline" href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">Google Cloud</a> con la cuenta de tu canal y crea un proyecto (cualquier nombre).</li>
              <li><b className="text-white">2.</b> Activa <a className="text-brand-2 underline" href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">YouTube Data API v3</a> y <a className="text-brand-2 underline" href="https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com" target="_blank" rel="noreferrer">YouTube Analytics API</a> (botón «Habilitar»).</li>
              <li><b className="text-white">3.</b> En <a className="text-brand-2 underline" href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer">Pantalla de consentimiento</a> elige «Externo», rellena nombre y email, añade tu email como usuario de prueba y después pulsa «Publicar aplicación».</li>
              <li><b className="text-white">4.</b> En <a className="text-brand-2 underline" href="https://console.cloud.google.com/apis/credentials/oauthclient" target="_blank" rel="noreferrer">Crear ID de cliente OAuth</a> elige «Aplicación web» y en «URI de redirección autorizados» pega esta dirección:
                <div className="mt-2 flex items-center gap-2 rounded-lg border border-line bg-black/40 p-2 font-mono text-xs text-amber-100"><span className="flex-1 break-all">{yt.redirect_uri}</span><button className="btn-ghost px-2 py-1" onClick={() => copy(yt.redirect_uri)}><Copy size={13} /></button></div></li>
              <li><b className="text-white">5.</b> Google te mostrará un <i>ID de cliente</i> y un <i>secreto</i>: pégalos aquí al lado.</li>
              <li><b className="text-white">6.</b> Pulsa «Conectar mi canal» y acepta los permisos.</li>
            </ol>
            <div className="space-y-3">
              {byKey.youtube_client_id && <SecretField item={byKey.youtube_client_id} onSaved={saved} />}
              {byKey.youtube_client_secret && <SecretField item={byKey.youtube_client_secret} onSaved={saved} />}
              <button className="btn-primary w-full" disabled={!oauthReady} onClick={connect}><Youtube size={16} /> Conectar mi canal de YouTube</button>
              <p className="text-[11px] text-slate-500">Mientras Google no audite tu proyecto, los vídeos se suben como privados. Puedes pedir la auditoría y más cuota en el formulario «YouTube API Services – Audit and Quota Extension».</p>
            </div>
          </div>
        )}
      </section>

      <div id="claves" className="space-y-6">
        {GROUPS.map((g) => (
          <Card key={g.title} title={<span className="flex items-center gap-2"><KeyRound size={16} className="text-brand" /> {g.title}</span>}>
            <p className="-mt-2 mb-3 text-xs text-slate-400">{g.desc}</p>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {g.keys.filter((k) => byKey[k]).map((k) => <SecretField key={k} item={byKey[k]} onSaved={saved} />)}
            </div>
            {g.keys.includes("gemini_api_key") && (byKey.gemini_api_key?.set || byKey.groq_api_key?.set || byKey.anthropic_api_key?.set) && (
              <button className="btn-ghost mt-3 text-xs" disabled={testing === "anthropic"} onClick={() => test("anthropic")}>{testing === "anthropic" ? "Probando…" : "Probar la IA"}</button>
            )}
            {g.keys.includes("elevenlabs_api_key") && byKey.elevenlabs_api_key?.set && (
              <button className="btn-ghost mt-3 text-xs" disabled={testing === "tts_elevenlabs"} onClick={() => test("tts_elevenlabs")}>Ver mis voces de ElevenLabs</button>
            )}
          </Card>
        ))}
      </div>

      <Card title="Estado de todos los servicios">
        <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {data.items.map((i: any) => (
            <div key={i.key} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel2 px-3 py-2 text-sm">
              <span className="text-slate-300">{i.name} <span className="text-[11px] text-slate-500">· {i.paid ? "de pago" : "gratis"}</span></span>
              {i.configured ? <Badge className="bg-emerald-500/15 text-emerald-300">Activa</Badge> : <Badge className="bg-amber-500/15 text-amber-300">Pendiente de configuración</Badge>}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
