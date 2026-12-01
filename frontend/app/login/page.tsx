"use client";
import { Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function Login() {
  const [setup, setSetup] = useState<boolean | null>(null);
  const [f, setF] = useState({ name: "", email: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    // Si el servidor aún está arrancando, reintenta en vez de mostrar el inicio de sesión por error.
    let stop = false;
    const check = () => api("/auth/status").then((r) => !stop && setSetup(r.needs_setup)).catch(() => { if (!stop) setTimeout(check, 3000); });
    check();
    return () => { stop = true; };
  }, []);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { await api(setup ? "/auth/setup" : "/auth/login", { method: "POST", json: f }); location.href = "/"; }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  if (setup === null) return <div className="grid min-h-screen place-items-center p-4 text-sm text-slate-400">Arrancando la aplicación… espera un momento.</div>;
  return (
    <div className="grid min-h-screen place-items-center p-4">
      <form onSubmit={submit} className="card w-full max-w-sm shadow-glow">
        <div className="mb-6 flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-brand to-brand-2"><Sparkles className="text-white" /></div>
          <div><div className="font-semibold text-white">ViralNews AI</div><div className="text-xs text-slate-400">{setup ? "Crea tu cuenta para empezar" : "Inicia sesión"}</div></div>
        </div>
        {setup && <p className="mb-4 rounded-xl border border-brand/30 bg-brand/10 p-3 text-xs text-slate-300">Es la primera vez que se abre esta aplicación. La cuenta que crees ahora será la propietaria.</p>}
        {setup && (<><label className="label">Tu nombre</label><input className="input mb-3" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></>)}
        <label className="label">Email</label>
        <input className="input mb-3" type="email" autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} autoFocus />
        <label className="label">Contraseña {setup && "(mínimo 8 caracteres)"}</label>
        <input className="input" type="password" autoComplete={setup ? "new-password" : "current-password"} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        {err && <p className="mt-2 text-sm text-rose-400">{err}</p>}
        <button className="btn-primary mt-5 w-full" disabled={busy || !f.email || !f.password}>{busy ? "Un momento…" : setup ? "Crear cuenta y entrar" : "Entrar"}</button>
      </form>
    </div>
  );
}
