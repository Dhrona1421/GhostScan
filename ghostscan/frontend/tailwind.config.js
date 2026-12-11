/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ["class", '[data-theme="dark"]'],
  content: [
    "./src/app/**/*.{ts,tsx}",
    "./src/components/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        void: "rgb(var(--canvas) / <alpha-value>)",
        panel: "rgb(var(--surface) / <alpha-value>)",
        "panel-alt": "rgb(var(--surface-raised) / <alpha-value>)",
        border: "rgb(var(--line) / <alpha-value>)",
        ink: "rgb(var(--ink) / <alpha-value>)",
        muted: "rgb(var(--muted) / <alpha-value>)",
        neon: {
          green: "rgb(var(--brand) / <alpha-value>)",
          cyan: "rgb(var(--accent) / <alpha-value>)",
          purple: "rgb(var(--violet) / <alpha-value>)",
          pink: "rgb(var(--pink) / <alpha-value>)",
        },
        risk: {
          info: "rgb(var(--risk-info) / <alpha-value>)",
          low: "rgb(var(--risk-low) / <alpha-value>)",
          medium: "rgb(var(--risk-medium) / <alpha-value>)",
          high: "rgb(var(--risk-high) / <alpha-value>)",
          critical: "rgb(var(--risk-critical) / <alpha-value>)",
        },
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        glow: "0 8px 24px rgb(var(--brand) / 0.12)",
        "glow-cyan": "0 8px 24px rgb(var(--accent) / 0.12)",
        "glow-purple": "0 8px 24px rgb(var(--violet) / 0.12)",
        panel: "0 24px 70px rgb(0 0 0 / 0.18)",
      },
      backgroundImage: {
        grid: "linear-gradient(rgb(var(--line) / 0.2) 1px, transparent 1px), linear-gradient(90deg, rgb(var(--line) / 0.2) 1px, transparent 1px)",
      },
      backgroundSize: {
        grid: "36px 36px",
      },
      animation: {
        "pulse-slow": "pulse 4s cubic-bezier(0.4, 0, 0.6, 1) infinite",
      },
    },
  },
  plugins: [],
};
