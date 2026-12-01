"use client";
import clsx from "clsx";
import { BarChart3, CalendarDays, Clapperboard, Cog, LayoutDashboard, LogOut, Menu, Newspaper, PlugZap, ScrollText, Sparkles, UserRound, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Toaster } from "./ui";

const NAV = [
  { href: "/", label: "Panel", icon: LayoutDashboard },
  { href: "/noticias", label: "Noticias", icon: Newspaper },
  { href: "/videos", label: "Vídeos", icon: Clapperboard },
  { href: "/calendario", label: "Calendario", icon: CalendarDays },
  { href: "/analitica", label: "Analítica", icon: BarChart3 },
  { href: "/configuracion", label: "Configuración", icon: Cog },
  { href: "/integraciones", label: "Integraciones", icon: PlugZap },
  { href: "/registros", label: "Registros", icon: ScrollText },
  { href: "/cuenta", label: "Cuenta", icon: UserRound },
];

export default function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [version, setVersion] = useState("");
  useEffect(() => { fetch("/api/health").then((r) => r.json()).then((d) => setVersion(d.version || "")).catch(() => {}); }, []);
  if (path.startsWith("/login")) return <>{children}<Toaster /></>;
  const nav = (
    <nav className="flex flex-col gap-1">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = href === "/" ? path === "/" : path.startsWith(href);
        return (
          <Link key={href} href={href} onClick={() => setOpen(false)}
            className={clsx("flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition", active ? "bg-brand/15 text-white shadow-glow" : "text-slate-400 hover:bg-panel2 hover:text-slate-100")}>
            <Icon size={18} /> {label}
          </Link>
        );
      })}
    </nav>
  );
  const logo = (
    <div className="flex items-center gap-2.5 px-2">
      <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-brand to-brand-2"><Sparkles size={18} className="text-white" /></div>
      <div><div className="text-sm font-semibold text-white">ViralNews AI</div><div className="text-[11px] text-slate-500">Fábrica de Shorts</div></div>
    </div>
  );
  const logout = async () => { await api("/auth/logout", { method: "POST" }); location.href = "/login"; };
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col justify-between border-r border-line bg-panel/60 p-4 backdrop-blur lg:flex">
        <div className="flex flex-col gap-8">{logo}{nav}</div>
        <div>
          <button onClick={logout} className="flex items-center gap-2 px-3 py-2 text-sm text-slate-500 hover:text-slate-200"><LogOut size={16} /> Cerrar sesión</button>
          <div className="px-3 text-[11px] text-slate-600">Versión {version || "…"}</div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-line bg-bg/80 px-4 py-3 backdrop-blur lg:hidden">
          {logo}
          <button onClick={() => setOpen(!open)} className="btn-ghost px-2">{open ? <X size={18} /> : <Menu size={18} />}</button>
        </header>
        {open && <div className="border-b border-line bg-panel p-3 lg:hidden">{nav}<button onClick={logout} className="mt-2 px-3 py-2 text-sm text-slate-500">Cerrar sesión</button></div>}
        <main className="mx-auto w-full max-w-[1400px] flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
      <Toaster />
    </div>
  );
}
