/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: [
    "./src/app/**/*.{ts,tsx}",
    "./src/components/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        void: "#05070a",
        panel: "#0b0f0e",
        "panel-alt": "#0f1613",
        border: "#1f3d33",
        neon: {
          green: "#39ff14",
          cyan: "#00e5ff",
          purple: "#a970ff",
          pink: "#ff2e88",
        },
        risk: {
          info: "#6b7280",
          low: "#39ff14",
          medium: "#facc15",
          high: "#ff8a2e",
          critical: "#ff2e4d",
        },
      },
      fontFamily: {
        mono: ["'JetBrains Mono'", "'Fira Code'", "monospace"],
        sans: ["'Inter'", "sans-serif"],
      },
      boxShadow: {
        glow: "0 0 20px rgba(57, 255, 20, 0.35)",
        "glow-cyan": "0 0 20px rgba(0, 229, 255, 0.35)",
        "glow-purple": "0 0 20px rgba(169, 112, 255, 0.35)",
      },
      backgroundImage: {
        grid: "linear-gradient(rgba(57,255,20,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(57,255,20,0.06) 1px, transparent 1px)",
      },
      backgroundSize: {
        grid: "36px 36px",
      },
      animation: {
        "pulse-slow": "pulse 4s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        scan: "scan 3s linear infinite",
        flicker: "flicker 2.8s linear infinite",
      },
      keyframes: {
        scan: {
          "0%": { transform: "translateY(-100%)" },
          "100%": { transform: "translateY(100%)" },
        },
        flicker: {
          "0%, 19%, 21%, 23%, 25%, 54%, 56%, 100%": { opacity: 1 },
          "20%, 24%, 55%": { opacity: 0.6 },
        },
      },
    },
  },
  plugins: [],
};
