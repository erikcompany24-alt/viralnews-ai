import type { MetadataRoute } from "next";

// Permite instalar el panel como aplicación de escritorio (Chrome/Edge: icono «Instalar» en la barra de direcciones).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "ViralNews AI",
    short_name: "ViralNews",
    description: "Fábrica autónoma de Shorts de noticias",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#0b0b14",
    theme_color: "#0b0b14",
    lang: "es",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
