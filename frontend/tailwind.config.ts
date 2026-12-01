import type { Config } from "tailwindcss";
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#07080d", panel: "#0e1018", panel2: "#141724", line: "#22263a",
        brand: { DEFAULT: "#7c5cff", 2: "#22d3ee" },
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      boxShadow: { glow: "0 0 0 1px rgba(124,92,255,.35), 0 8px 40px -12px rgba(124,92,255,.45)" },
    },
  },
  plugins: [],
} satisfies Config;
