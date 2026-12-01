export const VIDEO_STATUS: Record<string, { label: string; color: string }> = {
  queued: { label: "En cola", color: "bg-slate-500/20 text-slate-300" },
  scripting: { label: "Guion", color: "bg-violet-500/20 text-violet-300" },
  voice: { label: "Voz", color: "bg-violet-500/20 text-violet-300" },
  assets: { label: "Recursos", color: "bg-sky-500/20 text-sky-300" },
  rendering: { label: "Montando", color: "bg-sky-500/20 text-sky-300" },
  qc: { label: "Control calidad", color: "bg-amber-500/20 text-amber-300" },
  pending_review: { label: "Pendiente revisión", color: "bg-amber-500/20 text-amber-300" },
  approved: { label: "Aprobado", color: "bg-emerald-500/20 text-emerald-300" },
  scheduled: { label: "Programado · falta subir", color: "bg-cyan-500/20 text-cyan-300" },
  uploading: { label: "Subiendo", color: "bg-cyan-500/20 text-cyan-300" },
  uploaded: { label: "En YouTube (programado)", color: "bg-cyan-500/20 text-cyan-300" },
  published: { label: "Publicado", color: "bg-emerald-500/20 text-emerald-300" },
  failed: { label: "Error", color: "bg-rose-500/20 text-rose-300" },
  rejected: { label: "Rechazado", color: "bg-slate-600/30 text-slate-400" },
};
export const STORY_STATUS: Record<string, { label: string; color: string }> = {
  detected: { label: "Detectada", color: "bg-slate-500/20 text-slate-300" },
  analyzed: { label: "Analizada", color: "bg-violet-500/20 text-violet-300" },
  in_production: { label: "En producción", color: "bg-sky-500/20 text-sky-300" },
  done: { label: "Vídeo creado", color: "bg-emerald-500/20 text-emerald-300" },
  discarded: { label: "Descartada", color: "bg-rose-500/15 text-rose-300" },
};
export const MODES: Record<string, { label: string; desc: string }> = {
  automatic: { label: "Automático", desc: "Encuentra noticias, genera vídeos y los programa/publica sin intervención." },
  supervised: { label: "Supervisado", desc: "Genera los vídeos pero espera tu aprobación antes de publicarlos." },
  manual: { label: "Manual", desc: "Tú eliges qué noticias se convierten en vídeo." },
};
