"use client";
import { AlertTriangle, CheckCircle2, Clapperboard, Eye, Loader2, Newspaper, Pause, Play, Radar, Send, Sparkles, Timer, Youtube } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import Onboarding from "@/components/Onboarding";
import { Card, Empty, Pending, Progress, VideoStatus, toast } from "@/components/ui";
import { ago, api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { MODES } from "@/lib/labels";

export default function Dashboard() {
  const { data: d, reload } = useApi<any>("/dashboard", 8000);
  const [busy, setBusy] = useState(false);
  if (!d) return <div className="flex items-center gap-2 text-slate-400"><Loader2 className="animate-spin" size={16} /> Cargando panel…</div>;
  const toggle = async () => {
    setBusy(true);
    try {
      await api(d.automation_enabled ? "/automation/stop" : "/automation/start", { method: "POST" });
      toast(d.automation_enabled ? "Automatización detenida" : "Automatización activada");
      reload();
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  const tickAge = d.health.scheduler_last_tick ? (Date.now() - new Date(d.health.scheduler_last_tick).getTime()) / 1000 : null;
  const schedulerOk = tickAge !== null && tickAge < 180;
  const k = d.kpis;
  const KPIS = [
    { label: "Noticias detectadas hoy", value: k.detected_today, icon: Newspaper },
    { label: "Seleccionadas hoy", value: k.selected_today, icon: Sparkles },
    { label: "En producción", value: k.in_production, icon: Loader2 },
    { label: "Terminados", value: k.finished, icon: Clapperboard, hint: k.pending_review ? `${k.pending_review} por revisar` : undefined },
    { label: "Programados", value: k.scheduled, icon: Timer },
    { label: "Publicados", value: k.published, icon: Send },
    { label: "Errores", value: k.errors, icon: AlertTriangle, danger: k.errors > 0 },
    { label: "Visualizaciones", value: fmtNum(k.total_views), icon: Eye },
  ];
  return (
    <div className="space-y-6">
      <Onboarding />
      {/* Hero de automatización */}
      <section className="card relative overflow-hidden">
        <div className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-brand/20 blur-3xl" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex items-center gap-2 text-xs uppercase tracking-widest text-slate-400">
              <span className={`h-2 w-2 rounded-full ${d.automation_enabled ? "animate-pulse bg-emerald-400" : "bg-slate-500"}`} />
              {d.automation_enabled ? "Sistema automático en marcha" : "Automatización detenida"}
            </div>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-white">Productora de noticias virales</h1>
            <p className="mt-1 max-w-2xl text-sm text-slate-400">
              Modo <b className="text-slate-200">{MODES[d.mode]?.label}</b> · {d.videos_per_day} Shorts al día. {MODES[d.mode]?.desc}
            </p>
            <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-500">
              <span className={schedulerOk ? "text-emerald-400" : "text-amber-400"}>● Planificador {schedulerOk ? `activo (${Math.round(tickAge!)} s)` : "sin latido"}</span>
              <span className={d.health.workers.length ? "text-emerald-400" : "text-amber-400"}>● {d.health.workers.length} worker(s)</span>
              <span>Último rastreo: {ago(d.health.last_crawl)}</span>
            </div>
          </div>
          <button onClick={toggle} disabled={busy}
            className={`btn h-16 min-w-[280px] text-base font-semibold ${d.automation_enabled ? "border border-rose-500/40 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20" : "btn-primary"}`}>
            {busy ? <Loader2 className="animate-spin" /> : d.automation_enabled ? <Pause /> : <Play />}
            {d.automation_enabled ? "DETENER AUTOMATIZACIÓN" : "ACTIVAR AUTOMATIZACIÓN"}
          </button>
        </div>
        {d.health.production_status && (
          <div className="relative mt-4 rounded-xl border border-line bg-panel2 px-4 py-3 text-sm text-slate-300"><span className="text-slate-500">Producción: </span>{d.health.production_status}</div>
        )}
        {d.integrations_pending.length > 0 && (
          <div className="relative mt-4"><Pending>Pendiente de configuración: {d.integrations_pending.join(", ")}. <Link className="underline" href="/integraciones">Configurar integraciones</Link></Pending></div>
        )}
      </section>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
        {KPIS.map(({ label, value, icon: Icon, danger, hint }) => (
          <div key={label} className="card p-4">
            <Icon size={16} className={danger ? "text-rose-400" : "text-brand-2"} />
            <div className={`kpi mt-2 ${danger ? "text-rose-300" : ""}`}>{value}</div>
            <div className="text-xs text-slate-400">{label}</div>
            {hint && <div className="mt-1 text-[11px] text-amber-300">{hint}</div>}
          </div>
        ))}
      </div>

      <Card title="Flujo de producción">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
          {d.pipeline.map((s: any, i: number) => (
            <div key={s.key} className="relative rounded-xl border border-line bg-panel2 p-3">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Paso {i + 1}</div>
              <div className="mt-1 text-xs text-slate-300">{s.label}</div>
              <div className="mt-2 text-2xl font-semibold text-white">{s.count}</div>
              {i < d.pipeline.length - 1 && <div className="absolute -right-2 top-1/2 z-10 hidden -translate-y-1/2 text-slate-600 xl:block">→</div>}
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="Actividad de los últimos 14 días" className="xl:col-span-2">
          <div className="h-64">
            <ResponsiveContainer>
              <AreaChart data={d.series}>
                <defs>
                  <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#7c5cff" stopOpacity={0.5} /><stop offset="100%" stopColor="#7c5cff" stopOpacity={0} /></linearGradient>
                  <linearGradient id="g2" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#22d3ee" stopOpacity={0.5} /><stop offset="100%" stopColor="#22d3ee" stopOpacity={0} /></linearGradient>
                </defs>
                <CartesianGrid stroke="#22263a" vertical={false} />
                <XAxis dataKey="day" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip contentStyle={{ background: "#0e1018", border: "1px solid #22263a", borderRadius: 12 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="detected" name="Noticias" stroke="#64748b" fill="transparent" />
                <Area type="monotone" dataKey="produced" name="Vídeos creados" stroke="#7c5cff" fill="url(#g1)" />
                <Area type="monotone" dataKey="published" name="Publicados" stroke="#22d3ee" fill="url(#g2)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title={<span className="flex items-center gap-2"><Youtube size={16} className="text-rose-500" /> Canal</span>}>
          {d.channel.connected ? (
            <div>
              <div className="flex items-center gap-3">
                {d.channel.thumbnail && <img src={d.channel.thumbnail} className="h-12 w-12 rounded-full" alt="" />}
                <div className="font-medium text-white">{d.channel.title}</div>
              </div>
              <div className="mt-4 grid grid-cols-3 gap-2 text-center">
                <div><div className="text-xl font-semibold text-white">{fmtNum(d.channel.subscribers)}</div><div className="text-[11px] text-slate-400">Suscriptores</div></div>
                <div><div className="text-xl font-semibold text-white">{fmtNum(d.channel.views)}</div><div className="text-[11px] text-slate-400">Vistas</div></div>
                <div><div className="text-xl font-semibold text-white">{fmtNum(d.channel.videos)}</div><div className="text-[11px] text-slate-400">Vídeos</div></div>
              </div>
            </div>
          ) : (
            <div className="space-y-3"><Pending>YouTube pendiente de configuración. No se muestran estadísticas hasta conectar el canal.</Pending>
              <Link href="/integraciones" className="btn-ghost w-full">Conectar canal</Link></div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="Vídeos en proceso" action={<Link href="/videos" className="text-xs text-brand-2">Ver todos</Link>}>
          {d.in_progress.length === 0 ? <Empty>Nada en producción ahora mismo.</Empty> : (
            <ul className="space-y-3">
              {d.in_progress.map((v: any) => (
                <li key={v.id}><Link href={`/videos/${v.id}`} className="block rounded-xl border border-line bg-panel2 p-3 hover:border-brand/50">
                  <div className="flex items-center justify-between gap-2"><span className="line-clamp-1 text-sm text-slate-200">{v.title}</span><VideoStatus status={v.status} /></div>
                  <div className="mt-2 text-[11px] text-slate-500">{v.stage_detail}</div>
                  <Progress value={v.progress} className="mt-2" />
                </Link></li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Próximas publicaciones" action={<Link href="/calendario" className="text-xs text-brand-2">Calendario</Link>}>
          {d.upcoming.length === 0 ? <Empty>No hay publicaciones programadas.</Empty> : (
            <ul className="space-y-2">
              {d.upcoming.map((v: any) => (
                <li key={v.id}><Link href={`/videos/${v.id}`} className="flex items-center gap-3 rounded-xl border border-line bg-panel2 p-2 hover:border-brand/50">
                  {v.has_thumbnail ? <img src={`/api/videos/${v.id}/thumbnail`} className="h-14 w-8 rounded object-cover" alt="" /> : <div className="h-14 w-8 rounded bg-line" />}
                  <div className="min-w-0 flex-1"><div className="line-clamp-1 text-sm text-slate-200">{v.title}</div><div className="text-xs text-cyan-300">{fmtDate(v.scheduled_at)}</div></div>
                  <VideoStatus status={v.status} />
                </Link></li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Errores recientes" action={<Link href="/registros" className="text-xs text-brand-2">Registros</Link>}>
          {d.errors.length === 0 && d.failed_videos.length === 0 ? (
            <div className="flex items-center gap-2 text-sm text-emerald-300"><CheckCircle2 size={16} /> Sin errores en las últimas 48 h</div>
          ) : (
            <ul className="space-y-2">
              {d.failed_videos.map((v: any) => (
                <li key={`v${v.id}`}><Link href={`/videos/${v.id}`} className="block rounded-xl border border-rose-500/30 bg-rose-500/5 p-3 text-xs">
                  <div className="font-medium text-rose-200">Vídeo #{v.id}: {v.title}</div><div className="mt-1 line-clamp-2 text-rose-300/80">{v.error}</div></Link></li>
              ))}
              {d.errors.map((e: any, i: number) => (
                <li key={i} className="rounded-xl border border-line bg-panel2 p-3 text-xs"><div className="text-slate-400">{e.component} · {ago(e.ts)}</div><div className="mt-1 line-clamp-2 text-slate-300">{e.message}</div></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <p className="flex items-center gap-2 text-xs text-slate-500"><Radar size={14} /> El panel se actualiza solo cada 8 segundos.</p>
    </div>
  );
}
