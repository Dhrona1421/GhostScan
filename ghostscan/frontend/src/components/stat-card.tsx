"use client";

import { motion } from "framer-motion";
import { LucideIcon } from "lucide-react";

export function StatCard({
  label,
  value,
  icon: Icon,
  accent = "green",
  delay = 0,
}: {
  label: string;
  value: string | number;
  icon: LucideIcon;
  accent?: "green" | "cyan" | "purple";
  delay?: number;
}) {
  const accentClasses = {
    green: "text-neon-green shadow-glow border-neon-green/20",
    cyan: "text-neon-cyan shadow-glow-cyan border-neon-cyan/20",
    purple: "text-neon-purple shadow-glow-purple border-neon-purple/20",
  }[accent];

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay }}
      className={`glass rounded-xl p-5 border ${accentClasses}`}
    >
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs font-mono uppercase tracking-widest text-neon-green/50">{label}</span>
        <Icon className="w-4 h-4 opacity-70" />
      </div>
      <div className="text-3xl font-mono font-bold text-glow">{value}</div>
    </motion.div>
  );
}
