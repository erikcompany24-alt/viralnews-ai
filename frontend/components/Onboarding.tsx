"use client";
import { CheckCircle2, Circle, Rocket } from "lucide-react";
import Link from "next/link";
import { useApi } from "@/lib/api";

export default function Onboarding() {
  const { data } = useApi<any>("/onboarding", 15000);
  if (!data || data.complete) return null;
  const done = data.steps.filter((s: any) => s.done).length;
  return (
    <section className="card border-brand/40">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 font-semibold text-white"><Rocket size={18} className="text-brand" /> Primeros pasos</h2>
        <span className="text-xs text-slate-400">{done} de {data.steps.length} completados</span>
      </div>
      <ol className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
        {data.steps.map((s: any, i: number) => (
          <li key={s.key}>
            <Link href={s.href} className={`flex items-center gap-3 rounded-xl border p-3 text-sm transition ${s.done ? "border-emerald-500/30 bg-emerald-500/5 text-slate-400" : "border-line bg-panel2 text-slate-200 hover:border-brand/60"}`}>
              {s.done ? <CheckCircle2 size={18} className="shrink-0 text-emerald-400" /> : <Circle size={18} className="shrink-0 text-slate-500" />}
              <span><span className="text-slate-500">{i + 1}.</span> {s.title}</span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
