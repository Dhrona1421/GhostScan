"use client";

import { motion } from "framer-motion";
import { LucideIcon } from "lucide-react";

const accents = {
  green: { icon: "bg-neon-green/10 text-neon-green", mark: "bg-neon-green" },
  cyan: { icon: "bg-neon-cyan/10 text-neon-cyan", mark: "bg-neon-cyan" },
  purple: { icon: "bg-neon-purple/10 text-neon-purple", mark: "bg-neon-purple" },
};

export function StatCard({
  label,
  value,
  icon: Icon,
  accent = "green",
  detail,
  delay = 0,
}: {
  label: string;
  value: string | number;
  icon: LucideIcon;
  accent?: keyof typeof accents;
  detail: string;
  delay?: number;
}) {
  const color = accents[accent];
  return (
    <motion.section
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, delay }}
      className="relative overflow-hidden rounded-xl border border-border bg-panel p-4 shadow-sm sm:p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-[11px] font-semibold uppercase tracking-[0.13em] text-muted">{label}</p>
          <p className="mt-3 text-[27px] font-semibold leading-none tracking-tight text-ink tabular-nums">{value}</p>
        </div>
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${color.icon}`}>
          <Icon className="h-4 w-4" aria-hidden="true" />
        </span>
      </div>
      <p className="mt-3 truncate text-xs text-muted">{detail}</p>
      <span className={`absolute bottom-0 left-4 h-[2px] w-8 rounded-full opacity-70 ${color.mark}`} />
    </motion.section>
  );
}
