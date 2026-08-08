"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  FolderKanban,
  Boxes,
  Server,
  Globe,
  Activity,
  ShieldAlert,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  CartesianGrid,
} from "recharts";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { StatCard } from "@/components/stat-card";
import { api } from "@/lib/api";
import { DashboardStats } from "@/lib/types";

const RISK_COLORS: Record<string, string> = {
  info: "#6b7280",
  low: "#39ff14",
  medium: "#facc15",
  high: "#ff8a2e",
  critical: "#ff2e4d",
};

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get("/dashboard/stats")
      .then((res) => setStats(res.data))
      .catch(() => setError("Failed to load dashboard stats."));
  }, []);

  const riskData = stats
    ? Object.entries(stats.risk_overview).map(([name, value]) => ({ name, value }))
    : [];

  return (
    <AuthenticatedShell>
      <main className="p-8 max-w-7xl mx-auto">
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mb-8">
          <h1 className="font-mono text-2xl text-neon-green text-glow">Overview</h1>
          <p className="text-sm text-neon-green/50 font-mono mt-1">
            Live status across all authorized engagements.
          </p>
        </motion.div>

        {error && <p className="text-risk-critical font-mono text-sm mb-4">{error}</p>}

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <StatCard label="Projects" value={stats?.total_projects ?? "—"} icon={FolderKanban} accent="green" delay={0} />
          <StatCard label="Assets" value={stats?.total_assets ?? "—"} icon={Boxes} accent="cyan" delay={0.05} />
          <StatCard label="Hosts" value={stats?.total_hosts ?? "—"} icon={Server} accent="purple" delay={0.1} />
          <StatCard label="Domains" value={stats?.total_domains ?? "—"} icon={Globe} accent="green" delay={0.15} />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
            className="glass rounded-xl p-6 lg:col-span-2"
          >
            <div className="flex items-center gap-2 mb-4 text-neon-cyan">
              <Activity className="w-4 h-4" />
              <h2 className="font-mono text-sm tracking-widest uppercase">Technology Summary</h2>
            </div>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={stats?.technology_summary ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f3d33" />
                <XAxis dataKey="name" stroke="#39ff1480" fontSize={12} />
                <YAxis stroke="#39ff1480" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ background: "#0b0f0e", border: "1px solid #1f3d33", fontFamily: "monospace" }}
                  labelStyle={{ color: "#39ff14" }}
                />
                <Bar dataKey="count" fill="#00e5ff" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.25 }}
            className="glass rounded-xl p-6"
          >
            <div className="flex items-center gap-2 mb-4 text-neon-purple">
              <ShieldAlert className="w-4 h-4" />
              <h2 className="font-mono text-sm tracking-widest uppercase">Risk Overview</h2>
            </div>
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie data={riskData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={4}>
                  {riskData.map((entry) => (
                    <Cell key={entry.name} fill={RISK_COLORS[entry.name] || "#39ff14"} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: "#0b0f0e", border: "1px solid #1f3d33", fontFamily: "monospace" }} />
              </PieChart>
            </ResponsiveContainer>
          </motion.div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
          className="glass rounded-xl p-6"
        >
          <h2 className="font-mono text-sm tracking-widest uppercase text-neon-green mb-4">Recent Scan Activity</h2>
          <div className="space-y-2">
            {stats?.recent_scan_jobs?.length ? (
              stats.recent_scan_jobs.map((job) => (
                <div
                  key={job.id}
                  className="flex items-center justify-between text-sm font-mono px-3 py-2 rounded-md bg-black/30 border border-border"
                >
                  <span className="text-neon-green/80">{job.scan_type}</span>
                  <span className="text-neon-cyan/70">{job.target}</span>
                  <span
                    className={
                      job.status === "completed"
                        ? "text-neon-green"
                        : job.status === "failed"
                        ? "text-risk-critical"
                        : "text-neon-purple"
                    }
                  >
                    {job.status}
                  </span>
                </div>
              ))
            ) : (
              <p className="text-neon-green/40 font-mono text-sm">No scan jobs yet.</p>
            )}
          </div>
        </motion.div>
      </main>
    </AuthenticatedShell>
  );
}
