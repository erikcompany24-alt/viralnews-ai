"use client";
import { Trash2, UserPlus } from "lucide-react";
import { useState } from "react";
import { Card, PageHeader, toast } from "@/components/ui";
import { api, fmtDate, useApi } from "@/lib/api";

export default function Cuenta() {
  const { data: me } = useApi<any>("/auth/me");
  const { data: users, reload } = useApi<any[]>("/users");
  const [pw, setPw] = useState({ current: "", new: "" });
  const [nu, setNu] = useState({ name: "", email: "", password: "" });
  const run = async (fn: () => Promise<any>, ok: string) => { try { await fn(); toast(ok); reload(); } catch (e: any) { toast(e.message, "err"); } };
  return (
    <div className="space-y-6">
      <PageHeader title="Cuenta" subtitle={me ? `Has iniciado sesión como ${me.email}` : ""} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Cambiar contraseña">
          <label className="label">Contraseña actual</label><input type="password" className="input" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
          <label className="label mt-3">Nueva contraseña</label><input type="password" className="input" value={pw.new} onChange={(e) => setPw({ ...pw, new: e.target.value })} />
          <button className="btn-primary mt-4" onClick={() => run(async () => { await api("/auth/password", { method: "POST", json: pw }); setPw({ current: "", new: "" }); }, "Contraseña cambiada")}>Guardar</button>
        </Card>
        <Card title="Personas con acceso">
          <ul className="mb-4 divide-y divide-line">
            {users?.map((u) => (
              <li key={u.id} className="flex items-center justify-between py-2 text-sm">
                <div><div className="text-white">{u.name || u.email}</div><div className="text-xs text-slate-500">{u.email} · desde {fmtDate(u.created_at, { dateStyle: "medium" })}</div></div>
                {me?.id !== u.id && <button className="btn-ghost py-1" onClick={() => confirm(`¿Quitar el acceso a ${u.email}?`) && run(() => api(`/users/${u.id}`, { method: "DELETE" }), "Acceso eliminado")}><Trash2 size={14} /></button>}
              </li>
            ))}
          </ul>
          <div className="grid gap-2 sm:grid-cols-3">
            <input className="input" placeholder="Nombre" value={nu.name} onChange={(e) => setNu({ ...nu, name: e.target.value })} />
            <input className="input" placeholder="Email" value={nu.email} onChange={(e) => setNu({ ...nu, email: e.target.value })} />
            <input className="input" type="password" placeholder="Contraseña" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} />
          </div>
          <button className="btn-ghost mt-3" onClick={() => run(async () => { await api("/users", { method: "POST", json: nu }); setNu({ name: "", email: "", password: "" }); }, "Persona añadida")}><UserPlus size={16} /> Dar acceso</button>
        </Card>
      </div>
    </div>
  );
}
