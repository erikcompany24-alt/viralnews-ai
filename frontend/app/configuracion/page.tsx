"use client";
import { Loader2, Music, Plus, Save, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, Empty, PageHeader, Pending, toast } from "@/components/ui";
import { api, ago, useApi } from "@/lib/api";
import { MODES } from "@/lib/labels";

const COUNTRIES: Record<string, string> = { ES: "España", MX: "México", AR: "Argentina", CO: "Colombia", US: "Estados Unidos", GB: "Reino Unido", FR: "Francia" };

export default function Configuracion() {
  const { data, reload } = useApi<any>("/settings");
  const [c, setC] = useState<any>(null);
  const [newTime, setNewTime] = useState("12:00");
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(0);
  useEffect(() => { if (data && !c) setC(data.config); }, [data, c]);
  // Guardado automático: cada cambio se guarda solo al segundo, sin tener que pulsar el botón.
  useEffect(() => {
    if (!dirty || !c) return;
    const t = setTimeout(async () => {
      setSaving(true);
      try { await api("/settings", { method: "PUT", json: c }); toast("Guardado"); }
      catch (e: any) { toast(e.message, "err"); } finally { setSaving(false); }
    }, 1000);
    return () => clearTimeout(t);
  }, [dirty]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!data || !c) return <Loader2 className="animate-spin text-slate-500" />;
  const o = data.options;
  const set = (k: string, v: any) => { setC({ ...c, [k]: v }); setDirty((d) => d + 1); };
  const toggleIn = (k: string, v: string) => set(k, c[k].includes(v) ? c[k].filter((x: string) => x !== v) : [...c[k], v]);
  const save = async () => {
    setSaving(true);
    try { const r = await api("/settings", { method: "PUT", json: c }); setC(r.config); toast("Configuración guardada"); reload(); }
    catch (e: any) { toast(e.message, "err"); } finally { setSaving(false); }
  };
  const voices = c.voices[c.tts_provider] ?? {};
  return (
    <div className="space-y-6">
      <PageHeader title="Configuración y automatización" subtitle="Todo se aplica en el siguiente ciclo del planificador (cada minuto)."
        actions={<button className="btn-primary" onClick={save} disabled={saving}><Save size={16} /> {saving ? "Guardando…" : "Guardar (automático)"}</button>} />

      <Card title="Modo de funcionamiento">
        <div className="grid gap-3 md:grid-cols-3">
          {Object.entries(MODES).map(([k, m]) => (
            <button key={k} onClick={() => set("mode", k)} className={`rounded-xl border p-4 text-left transition ${c.mode === k ? "border-brand bg-brand/10 shadow-glow" : "border-line bg-panel2 hover:border-slate-600"}`}>
              <div className="font-medium text-white">{m.label}</div><div className="mt-1 text-xs text-slate-400">{m.desc}</div>
            </button>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Publicación">
          <label className="label">Vídeos diarios</label>
          <div className="flex flex-wrap gap-2">
            {[2, 3, 5, 10].map((n) => <button key={n} onClick={() => set("videos_per_day", n)} className={`rounded-lg border px-4 py-2 text-sm ${c.videos_per_day === n ? "border-brand bg-brand/15 text-white" : "border-line text-slate-400"}`}>{n}</button>)}
            <input type="number" min={1} max={50} className="input w-24" value={c.videos_per_day} onChange={(e) => set("videos_per_day", +e.target.value)} />
          </div>
          <label className="label mt-4">Horas de publicación ({o.timezone})</label>
          <div className="flex flex-wrap gap-2">
            {c.publish_times.sort().map((t: string) => (
              <span key={t} className="inline-flex items-center gap-1 rounded-lg border border-line bg-panel2 px-3 py-1.5 text-sm">{t}
                <button onClick={() => set("publish_times", c.publish_times.filter((x: string) => x !== t))}><X size={13} className="text-slate-500 hover:text-rose-400" /></button></span>
            ))}
            <input type="time" className="input w-28" value={newTime} onChange={(e) => setNewTime(e.target.value)} />
            <button className="btn-ghost" onClick={() => !c.publish_times.includes(newTime) && set("publish_times", [...c.publish_times, newTime])}><Plus size={14} /> Añadir</button>
          </div>
          {c.publish_times.length < c.videos_per_day && <p className="mt-2 text-xs text-amber-300">Hay menos horas que vídeos: las restantes se repartirán entre 09:00 y 23:00.</p>}
          {c.videos_per_day > 6 && <p className="mt-2 text-xs text-amber-300">Con la cuota estándar de YouTube (10.000 unidades/día) y el coste de subida por defecto caben unas 6 subidas diarias. Para {c.videos_per_day} pide ampliación de cuota (ver guía).</p>}
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div><label className="label">Visibilidad al publicar</label>
              <select className="input" value={c.privacy_after_publish} onChange={(e) => set("privacy_after_publish", e.target.value)}><option value="public">Público</option><option value="unlisted">Oculto</option></select></div>
            <div><label className="label">Margen de reserva</label>
              <input type="number" className="input" min={0} max={10} value={c.production_buffer} onChange={(e) => set("production_buffer", +e.target.value)} /></div>
          </div>
          <div className="mt-5 rounded-xl border border-line bg-panel2 p-4">
            <div className="text-sm font-medium text-white">Bandeja de revisión (modo Supervisado)</div>
            <p className="mt-1 text-xs text-slate-400">La app va creando vídeos de las mejores noticias nuevas para que los apruebes o rechaces. «Vídeos diarios» solo limita cuántos se publican; los aprobados que no caben hoy pasan al siguiente hueco libre.</p>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div><label className="label">Pendientes de revisar (máx.)</label>
                <input type="number" className="input" min={0} max={500} value={c.review_queue_max} onChange={(e) => set("review_queue_max", +e.target.value || 0)} />
                <p className="mt-1 text-[11px] text-slate-500">{c.review_queue_max > 0 ? `Para cuando haya ${c.review_queue_max} sin revisar.` : "0 = sin límite."}</p></div>
              <div><label className="label">Caducan sin revisar tras (h)</label>
                <input type="number" className="input" min={0} max={720} value={c.review_expiry_hours} onChange={(e) => set("review_expiry_hours", +e.target.value || 0)} />
                <p className="mt-1 text-[11px] text-slate-500">{c.review_expiry_hours > 0 ? `Se borran a las ${c.review_expiry_hours} h de la noticia.` : "0 = no se borran nunca."}</p></div>
              <div><label className="label">Máx. vídeos creados al día</label>
                <input type="number" className="input" min={1} max={100} value={c.max_created_per_day} onChange={(e) => set("max_created_per_day", +e.target.value)} />
                <p className="mt-1 text-[11px] text-slate-500">Protege los cupos gratis de la IA.</p></div>
            </div>
          </div>
        </Card>

        <Card title="Duración, idioma y narración">
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label">Duración mínima (s)</label><input type="number" className="input" value={c.duration_min} onChange={(e) => set("duration_min", +e.target.value)} /></div>
            <div><label className="label">Duración máxima (s)</label><input type="number" className="input" value={c.duration_max} onChange={(e) => set("duration_max", +e.target.value)} /></div>
          </div>
          <label className="label mt-4">Idioma</label>
          <select className="input" value={c.language} onChange={(e) => set("language", e.target.value)}><option value="es-ES">Español (España)</option></select>
          <p className="mt-1 text-[11px] text-slate-500">La arquitectura admite más idiomas (voces y prompts parametrizados); de momento sólo español de España.</p>
          <label className="label mt-4">Estilo de narración</label>
          <select className="input" value={c.narration_style} onChange={(e) => set("narration_style", e.target.value)}>
            <option value="dinamico">Dinámico y enérgico</option><option value="serio">Serio, tipo informativo</option><option value="cercano">Cercano y conversacional</option><option value="humor">Con ironía ligera</option>
          </select>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div><label className="label">Motor de voz</label>
              <select className="input" value={c.tts_provider} onChange={(e) => set("tts_provider", e.target.value)}>
                <option value="elevenlabs">ElevenLabs {o.tts.elevenlabs ? "" : "(pendiente)"}</option><option value="openai">OpenAI TTS {o.tts.openai ? "" : "(pendiente)"}</option>
                <option value="edge">Edge TTS (gratis)</option><option value="piper">Piper local {o.tts.piper ? "" : "(pendiente)"}</option>
              </select></div>
            <div><label className="label">Voz</label>
              <select className="input" value={c.voice_gender} onChange={(e) => set("voice_gender", e.target.value)}>
                <option value="male">Masculina</option><option value="female">Femenina</option><option value="alternate">Alternar</option></select></div>
          </div>
          {c.tts_provider !== "piper" && (
            <div className="mt-3 grid grid-cols-2 gap-3">
              {["male", "female"].map((g) => (
                <div key={g}><label className="label">ID voz {g === "male" ? "masculina" : "femenina"}</label>
                  <input className="input" value={voices[g] ?? ""} placeholder={c.tts_provider === "elevenlabs" ? "voice_id de ElevenLabs" : ""}
                    onChange={(e) => set("voices", { ...c.voices, [c.tts_provider]: { ...voices, [g]: e.target.value } })} /></div>
              ))}
            </div>
          )}
          {!o.tts[c.tts_provider] && <div className="mt-3"><Pending>Este motor de voz está pendiente de configuración. Mira Integraciones.</Pending></div>}
        </Card>
      </div>

      <Card title="Temática">
        <label className="label">Tipos de noticias a cubrir (marca ★ para priorizar)</label>
        <div className="flex flex-wrap gap-2">
          {Object.entries(o.categories).map(([k, l]: any) => {
            const on = c.categories.includes(k); const pri = c.priority_categories.includes(k);
            return (
              <span key={k} className={`inline-flex items-center overflow-hidden rounded-lg border text-sm ${on ? "border-brand/60 bg-brand/10 text-white" : "border-line text-slate-500"}`}>
                <button className="px-3 py-1.5" onClick={() => toggleIn("categories", k)}>{l}</button>
                {on && <button title="Prioritaria" className={`border-l border-line px-2 py-1.5 ${pri ? "text-amber-300" : "text-slate-600"}`} onClick={() => toggleIn("priority_categories", k)}>★</button>}
              </span>
            );
          })}
        </div>
        <label className="label mt-4">Países de interés</label>
        <div className="flex flex-wrap gap-2">
          {Object.entries(COUNTRIES).map(([k, l]) => <button key={k} onClick={() => toggleIn("countries", k)} className={`rounded-lg border px-3 py-1.5 text-sm ${c.countries.includes(k) ? "border-brand/60 bg-brand/10 text-white" : "border-line text-slate-500"}`}>{l}</button>)}
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <div><label className="label">Medios mínimos para contrastar</label><input type="number" min={1} className="input" value={c.min_sources} onChange={(e) => set("min_sources", +e.target.value)} /></div>
          <div><label className="label">Antigüedad máx. (h)</label><input type="number" className="input" value={c.max_story_age_hours} onChange={(e) => set("max_story_age_hours", +e.target.value)} /></div>
          <div><label className="label">Puntuación mínima</label><input type="number" className="input" value={c.min_score_auto} onChange={(e) => set("min_score_auto", +e.target.value)} /></div>
          <div><label className="label">Rastrear cada (min)</label><input type="number" min={5} className="input" value={c.crawl_interval_minutes} onChange={(e) => set("crawl_interval_minutes", +e.target.value)} /></div>
        </div>
      </Card>

      <Card title="Estilo visual y audio">
        <label className="label">Estilos permitidos (se alternan y se aprende cuál funciona mejor)</label>
        <div className="flex flex-wrap gap-2">
          {Object.entries(o.visual_styles).map(([k, l]: any) => <button key={k} onClick={() => toggleIn("visual_styles", k)} className={`rounded-lg border px-3 py-1.5 text-sm ${c.visual_styles.includes(k) ? "border-brand/60 bg-brand/10 text-white" : "border-line text-slate-500"}`}>{l}</button>)}
        </div>
        <div className="mt-4 flex flex-wrap gap-6 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={c.allow_ai_images} onChange={(e) => set("allow_ai_images", e.target.checked)} /> Generar imágenes IA si no hay material (se etiquetan)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={c.visual_ai_check} onChange={(e) => set("visual_ai_check", e.target.checked)} /> Revisar con IA que cada imagen encaja con lo que se narra (Gemini, gratis)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={c.music_enabled} onChange={(e) => set("music_enabled", e.target.checked)} /> Música de fondo</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={c.sfx_enabled} onChange={(e) => set("sfx_enabled", e.target.checked)} /> Efectos de sonido en transiciones</label>
          <label className="flex items-center gap-2">Volumen música <input type="number" className="input w-20" value={c.music_volume_db} onChange={(e) => set("music_volume_db", +e.target.value)} /> dB</label>
        </div>
      </Card>

      <MusicLibrary />
      <SourcesManager categories={o.categories} />
    </div>
  );
}

function MusicLibrary() {
  const { data, reload } = useApi<any[]>("/music");
  const [busy, setBusy] = useState(false);
  const upload = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault(); setBusy(true);
    const form = e.currentTarget;
    try {
      const res = await fetch("/api/music", { method: "POST", body: new FormData(form), credentials: "include" });
      if (!res.ok) throw new Error((await res.json()).detail);
      toast("Pista añadida"); form.reset(); reload();
    } catch (err: any) { toast(err.message, "err"); } finally { setBusy(false); }
  };
  return (
    <Card title={<span className="flex items-center gap-2"><Music size={16} /> Biblioteca de música con licencia</span>}>
      <p className="mb-3 text-xs text-slate-400">Sube sólo música que tengas derecho a usar (YouTube Audio Library, Pixabay Music, música propia o licenciada). El sistema elige la pista según el estado de ánimo del guion y añade la atribución a la descripción.</p>
      <form onSubmit={upload} className="grid gap-2 md:grid-cols-7">
        <input name="file" type="file" accept="audio/*" required className="input md:col-span-2" />
        <input name="title" placeholder="Título" required className="input" />
        <input name="artist" placeholder="Artista" className="input" />
        <input name="license" placeholder="Licencia (obligatoria)" required className="input" />
        <select name="mood" className="input"><option value="neutral">Neutral</option><option value="tension">Tensión</option><option value="upbeat">Animada</option><option value="emotional">Emotiva</option><option value="epic">Épica</option></select>
        <button className="btn-primary" disabled={busy}>{busy ? "Subiendo…" : "Subir"}</button>
        <input name="attribution" placeholder="Texto de atribución (si la licencia lo exige)" className="input md:col-span-7" />
      </form>
      <div className="mt-4">
        {!data?.length ? <Empty>Sin pistas: los vídeos se generan sin música hasta que subas alguna.</Empty> : (
          <ul className="divide-y divide-line">{data.map((t) => (
            <li key={t.id} className="flex items-center justify-between gap-3 py-2 text-sm">
              <div><span className="text-white">{t.title}</span> <span className="text-slate-500">· {t.artist} · {t.mood} · {Math.round(t.duration)} s</span><div className="text-[11px] text-slate-500">{t.license}</div></div>
              <div className="flex gap-2">
                <button className="btn-ghost py-1 text-xs" onClick={async () => { await api(`/music/${t.id}`, { method: "PATCH", json: { enabled: !t.enabled } }); reload(); }}>{t.enabled ? "Activa" : "Inactiva"}</button>
                <button className="btn-ghost py-1" onClick={async () => { await api(`/music/${t.id}`, { method: "DELETE" }); reload(); }}><Trash2 size={14} /></button>
              </div>
            </li>))}</ul>
        )}
      </div>
    </Card>
  );
}

const KINDS: Record<string, string> = { rss: "RSS", google_news: "Google News", google_trends: "Google Trends", reddit: "Reddit", youtube_trending: "YouTube Tendencias", hackernews: "Hacker News", newsapi: "NewsAPI", gdelt: "GDELT" };

function SourcesManager({ categories }: { categories: Record<string, string> }) {
  const { data, reload } = useApi<any[]>("/sources");
  const [form, setForm] = useState<any>({ kind: "rss", name: "", url: "", category: "actualidad", reliability: 0.7, is_signal_only: false, enabled: true, country: "ES", language: "es" });
  const add = async () => { try { await api("/sources", { method: "POST", json: form }); toast("Fuente añadida"); setForm({ ...form, name: "", url: "" }); reload(); } catch (e: any) { toast(e.message, "err"); } };
  const test = async (id: number) => { const r = await api(`/sources/${id}/test`, { method: "POST" }); toast(r.ok ? `OK: ${r.count} elementos. Ej.: ${r.sample?.[0] ?? ""}` : r.error, r.ok ? "ok" : "err"); };
  const update = async (s: any, patch: any) => { await api(`/sources/${s.id}`, { method: "PUT", json: { ...s, ...patch } }); reload(); };
  return (
    <Card title="Fuentes de información">
      <div className="mb-4 grid gap-2 md:grid-cols-6">
        <select className="input" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value, is_signal_only: ["google_trends", "reddit", "youtube_trending", "hackernews"].includes(e.target.value) })}>
          {Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <input className="input" placeholder="Nombre" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <input className="input md:col-span-2" placeholder={form.kind === "rss" ? "URL del feed RSS" : form.kind === "reddit" ? "subreddit (sin r/)" : form.kind === "google_news" ? "topic:TECHNOLOGY  ó  q:búsqueda" : "parámetro"} value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
        <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{Object.entries(categories).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <button className="btn-ghost" onClick={add} disabled={!form.name}><Plus size={14} /> Añadir</button>
      </div>
      {!data ? <Loader2 className="animate-spin" /> : (
        <div className="overflow-x-auto"><table className="w-full text-left text-xs">
          <thead className="text-slate-500"><tr><th className="py-2">Fuente</th><th>Tipo</th><th>Categoría</th><th>Fiabilidad</th><th>Último rastreo</th><th>Estado</th><th></th></tr></thead>
          <tbody>{data.map((s) => (
            <tr key={s.id} className={`border-t border-line ${s.enabled ? "text-slate-300" : "text-slate-600"}`}>
              <td className="py-2"><div className="font-medium">{s.name}</div><div className="max-w-[260px] truncate text-[11px] text-slate-500">{s.url}</div></td>
              <td>{KINDS[s.kind]}{s.is_signal_only && <Badge className="ml-1 bg-fuchsia-500/15 text-fuchsia-300">señal</Badge>}</td>
              <td>{categories[s.category] ?? s.category}</td>
              <td><input type="number" step={0.1} min={0} max={1} className="input w-20 py-1" defaultValue={s.reliability} onBlur={(e) => +e.target.value !== s.reliability && update(s, { reliability: +e.target.value })} /></td>
              <td>{s.last_fetch_at ? `${ago(s.last_fetch_at)} · ${s.items_last_fetch} nuevos` : "—"}</td>
              <td className="max-w-[260px]">{s.last_error ? <span className={s.last_error.startsWith("Pendiente") ? "text-amber-300" : "text-rose-300"}>{s.last_error.slice(0, 90)}</span> : s.last_fetch_at ? <span className="text-emerald-400">OK</span> : "—"}</td>
              <td className="whitespace-nowrap text-right">
                <button className="btn-ghost mr-1 py-1 text-xs" onClick={() => test(s.id)}>Probar</button>
                <button className="btn-ghost mr-1 py-1 text-xs" onClick={() => update(s, { enabled: !s.enabled })}>{s.enabled ? "Desactivar" : "Activar"}</button>
                <button className="btn-ghost py-1" onClick={async () => { await api(`/sources/${s.id}`, { method: "DELETE" }); reload(); }}><Trash2 size={13} /></button>
              </td>
            </tr>))}</tbody>
        </table></div>
      )}
    </Card>
  );
}
