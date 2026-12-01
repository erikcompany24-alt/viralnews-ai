"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error { status: number; constructor(m: string, s: number) { super(m); this.status = s; } }

export async function api<T = any>(path: string, opts: RequestInit & { json?: any } = {}): Promise<T> {
  const { json, ...rest } = opts;
  const res = await fetch(`/api${path}`, {
    credentials: "include",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...(rest.headers || {}) },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 401 && typeof window !== "undefined" && !location.pathname.startsWith("/login")) {
    location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j); } catch {}
    throw new ApiError(msg, res.status);
  }
  return res.json();
}

export function useApi<T = any>(path: string | null, intervalMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const p = useRef(path);
  p.current = path;
  const load = useCallback(async () => {
    if (!p.current) return;
    try { const d = await api<T>(p.current); setData(d); setError(null); }
    catch (e: any) { setError(e.message); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => {
    setLoading(true); load();
    if (!intervalMs) return;
    const t = setInterval(load, intervalMs);
    return () => clearInterval(t);
  }, [path, intervalMs, load]);
  return { data, error, loading, reload: load, setData };
}

export const fmtDate = (s?: string | null, opts: Intl.DateTimeFormatOptions = { dateStyle: "short", timeStyle: "short" }) =>
  s ? new Intl.DateTimeFormat("es-ES", opts).format(new Date(s)) : "—";
export const fmtNum = (n?: number | null) => (n == null ? "—" : new Intl.NumberFormat("es-ES", { notation: n > 99999 ? "compact" : "standard" }).format(n));
export const ago = (s?: string | null) => {
  if (!s) return "—";
  const m = Math.round((Date.now() - new Date(s).getTime()) / 60000);
  if (m < 1) return "ahora"; if (m < 60) return `hace ${m} min`; const h = Math.round(m / 60);
  if (h < 48) return `hace ${h} h`; return `hace ${Math.round(h / 24)} d`;
};
