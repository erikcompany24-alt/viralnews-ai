"use client";
import clsx from "clsx";
import { ReactNode, useEffect, useState } from "react";
import { STORY_STATUS, VIDEO_STATUS } from "@/lib/labels";

export function Card({ title, action, children, className }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={clsx("card", className)}>
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-300">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Badge({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium", className)}>{children}</span>;
}

export function VideoStatus({ status }: { status: string }) {
  const s = VIDEO_STATUS[status] ?? { label: status, color: "bg-slate-500/20" };
  return <Badge className={s.color}>{s.label}</Badge>;
}
export function StoryStatus({ status }: { status: string }) {
  const s = STORY_STATUS[status] ?? { label: status, color: "bg-slate-500/20" };
  return <Badge className={s.color}>{s.label}</Badge>;
}

export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div className={clsx("h-1.5 w-full overflow-hidden rounded-full bg-line", className)}>
      <div className="h-full rounded-full bg-gradient-to-r from-brand to-brand-2 transition-all duration-700" style={{ width: `${Math.max(2, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Score({ value }: { value: number }) {
  const c = value >= 70 ? "text-emerald-300 border-emerald-500/40" : value >= 50 ? "text-amber-300 border-amber-500/40" : "text-slate-400 border-line";
  return <div className={clsx("grid h-11 w-11 shrink-0 place-items-center rounded-xl border bg-panel2 text-sm font-bold", c)}>{Math.round(value)}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-dashed border-line p-8 text-center text-sm text-slate-500">{children}</div>;
}

export function Pending({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">⚠ {children}</div>;
}

let pushToast: (m: string, kind?: "ok" | "err") => void = () => {};
export const toast = (m: string, kind: "ok" | "err" = "ok") => pushToast(m, kind);
export function Toaster() {
  const [items, setItems] = useState<{ id: number; m: string; kind: string }[]>([]);
  useEffect(() => {
    pushToast = (m, kind = "ok") => {
      const id = Date.now() + Math.random();
      setItems((x) => [...x, { id, m, kind }]);
      setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 4500);
    };
  }, []);
  return (
    <div className="fixed bottom-4 right-4 z-50 flex max-w-sm flex-col gap-2">
      {items.map((t) => (
        <div key={t.id} className={clsx("rounded-xl border px-4 py-3 text-sm shadow-xl backdrop-blur", t.kind === "err" ? "border-rose-500/40 bg-rose-950/80 text-rose-100" : "border-emerald-500/30 bg-emerald-950/80 text-emerald-100")}>{t.m}</div>
      ))}
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className={clsx("card my-8 w-full", wide ? "max-w-5xl" : "max-w-2xl")} onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-4">
          <h3 className="text-lg font-semibold text-white">{title}</h3>
          <button className="text-slate-400 hover:text-white" onClick={onClose}>✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
