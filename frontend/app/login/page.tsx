"use client";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";

export default function Login() {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { await api("/auth/login", { method: "POST", json: { password: pw } }); location.href = "/"; }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="grid min-h-screen place-items-center p-4">
      <form onSubmit={submit} className="card w-full max-w-sm shadow-glow">
        <div className="mb-6 flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-brand to-brand-2"><Sparkles className="text-white" /></div>
          <div><div className="font-semibold text-white">ViralNews AI</div><div className="text-xs text-slate-400">Acceso al panel</div></div>
        </div>
        <label className="label">Contraseña de administrador</label>
        <input className="input" type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoFocus />
        {err && <p className="mt-2 text-sm text-rose-400">{err}</p>}
        <button className="btn-primary mt-5 w-full" disabled={busy || !pw}>{busy ? "Entrando…" : "Entrar"}</button>
      </form>
    </div>
  );
}
