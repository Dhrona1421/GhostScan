"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowUpRight,
  Boxes,
  Clock3,
  Database,
  FolderKanban,
  Globe,
  RefreshCw,
  Server,
  ShieldAlert,
  Workflow,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { StatCard } from "@/components/stat-card";
import { api } from "@/lib/api";
import { DashboardActivity, DashboardStats } from "@/lib/types";

const riskColors: Record<string, string> = {
  critical: "#ee606f",
  high: "#f08c4d",
  medium: "#ebb74a",
  low: "#36bf89",
  info: "#7d8b9e",
};
const chartPalette = ["#7ca0ff", "#3acade", "#b093ff", "#36bf89", "#ebb74a", "#f08c4d", "#ee606f"];
const severities = ["critical", "high", "medium", "low", "info"];

const chartTooltip = {
  contentStyle: {
    background: "rgb(var(--surface))",
    border: "1px solid rgb(var(--line))",
    borderRadius: 10,
    color: "rgb(var(--ink))",
    boxShadow: "0 12px 36px rgb(0 0 0 / 0.18)",
  },
  labelStyle: { color: "rgb(var(--ink))", fontWeight: 600 },
  itemStyle: { color: "rgb(var(--muted))", fontSize: 12 },
};

function formatDate(value: string | null) {
  if (!value) return "No successful sync recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Timestamp unavailable";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function activityIcon(event: DashboardActivity["event_type"]) {
  if (event === "domain_discovered") return Globe;
  if (event === "host_discovered") return Server;
  return Activity;
}

function activityCopy(event: DashboardActivity) {
  if (event.event_type === "domain_discovered") return "Domain first recorded";
  if (event.event_type === "host_discovered") return "Host first recorded";
  return `Historical job · ${event.status || "unknown"}`;
}

function EmptyChart({ text }: { text: string }) {
  return <div className="flex h-[240px] items-center justify-center px-6 text-center text-sm text-muted">{text}</div>;
}

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeRisk, setActiveRisk] = useState<string | null>(null);

  const load = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const response = await api.get<DashboardStats>("/dashboard/stats");
      setStats(response.data);
    } catch {
      setError("Dashboard data could not be loaded. Check your connection and project access, then try again.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const riskData = stats
    ? severities.map((name) => ({ name, value: stats.risk_overview[name] ?? 0 }))
    : [];
  const hasRisk = riskData.some((entry) => entry.value > 0);
  const hasInventory = Boolean(stats && (stats.total_assets + stats.total_domains + stats.total_hosts > 0));
  const riskTotal = riskData.reduce((sum, item) => sum + item.value, 0);

  return (
    <AuthenticatedShell>
      <main className="mx-auto w-full max-w-[1500px] space-y-6 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-neon-cyan/20 bg-neon-cyan/5 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-neon-cyan">
              <span className="h-1.5 w-1.5 rounded-full bg-neon-cyan" /> Authorized inventory
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-[28px]">Security overview</h1>
            <p className="mt-1.5 max-w-2xl text-sm text-muted">An evidence-led view of assets and historical records available to your account.</p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <div className="rounded-lg border border-border bg-panel px-3 py-2">
              <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">Last successful sync</div>
              <div className="mt-1 flex items-center gap-1.5 text-xs font-medium text-ink">
                <Clock3 className="h-3.5 w-3.5 text-neon-cyan" />
                {loading ? "Loading…" : formatDate(stats?.last_successful_sync ?? null)}
              </div>
            </div>
            <button
              type="button"
              onClick={() => void load(true)}
              disabled={loading || refreshing}
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-panel px-3 text-xs font-medium text-ink transition hover:border-neon-cyan/40 hover:bg-panel-alt disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
        </section>

        {error && (
          <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-risk-critical/25 bg-risk-critical/5 px-4 py-3 text-sm text-risk-critical">
            <span>{error}</span>
            <button type="button" onClick={() => void load()} className="font-semibold underline underline-offset-4">Retry</button>
          </div>
        )}

        {loading && !stats ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            {Array.from({ length: 6 }).map((_, index) => <div key={index} className="skeleton h-[122px]" />)}
          </div>
        ) : stats ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
              <StatCard label="Projects" value={stats.total_projects.toLocaleString()} icon={FolderKanban} detail="Accessible workspaces" accent="green" delay={0} />
              <StatCard label="Root domains" value={(stats.total_domains - stats.total_subdomains).toLocaleString()} icon={Globe} detail="Recorded in project inventory" accent="cyan" delay={0.04} />
              <StatCard label="Subdomains" value={stats.total_subdomains.toLocaleString()} icon={Workflow} detail="Recorded child domains" accent="purple" delay={0.08} />
              <StatCard label="Hosts" value={stats.total_hosts.toLocaleString()} icon={Server} detail="Host records, not port scans" accent="green" delay={0.12} />
              <StatCard label="Inventory entries" value={stats.total_assets.toLocaleString()} icon={Boxes} detail="Generic asset records" accent="cyan" delay={0.16} />
              <StatCard label="Technologies" value={stats.total_technologies.toLocaleString()} icon={Database} detail="Catalogued technologies" accent="purple" delay={0.2} />
            </div>

            {!hasInventory && (
              <section className="flex flex-col gap-4 rounded-xl border border-neon-cyan/20 bg-neon-cyan/5 p-5 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-ink">Start with an authorized project</h2>
                  <p className="mt-1 max-w-2xl text-xs leading-5 text-muted">There are no domain, host, or generic asset records in the projects visible to you. GhostScan does not create sample scan results.</p>
                </div>
                <Link href="/projects" className="inline-flex items-center justify-center rounded-lg bg-neon-green px-3.5 py-2.5 text-xs font-semibold text-void transition hover:opacity-90">Open projects</Link>
              </section>
            )}

            <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <article className="rounded-xl border border-border bg-panel p-4 sm:p-5 xl:col-span-8">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-sm font-semibold text-ink"><Activity className="h-4 w-4 text-neon-cyan" /> Recorded inventory over time</div>
                    <p className="mt-1 text-xs text-muted">First-seen domains and hosts, plus created generic inventory rows.</p>
                  </div>
                  <span className="rounded-md border border-border bg-panel-alt px-2 py-1 text-[10px] font-medium text-muted">Last 30 days</span>
                </div>
                {hasInventory && stats.asset_growth.some((point) => point.cumulative_records > 0) ? (
                  <div className="mt-5 h-[250px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={stats.asset_growth} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
                        <defs>
                          <linearGradient id="surfaceGrowthFill" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor="#7ca0ff" stopOpacity={0.28} />
                            <stop offset="90%" stopColor="#7ca0ff" stopOpacity={0.015} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid stroke="rgb(var(--line) / 0.6)" strokeDasharray="3 5" vertical={false} />
                        <XAxis dataKey="date" tickFormatter={(value) => new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" })} tick={{ fill: "rgb(var(--muted))", fontSize: 10 }} axisLine={false} tickLine={false} minTickGap={22} />
                        <YAxis allowDecimals={false} tick={{ fill: "rgb(var(--muted))", fontSize: 10 }} axisLine={false} tickLine={false} width={34} />
                        <Tooltip {...chartTooltip} labelFormatter={(value) => new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { dateStyle: "medium" })} formatter={(value, name) => [Number(value ?? 0).toLocaleString(), name === "cumulative_records" ? "Cumulative records" : "Added that day"]} />
                        <Area type="monotone" dataKey="cumulative_records" name="Cumulative records" stroke="#7ca0ff" strokeWidth={2.5} fill="url(#surfaceGrowthFill)" activeDot={{ r: 4, strokeWidth: 0 }} />
                        <Area type="monotone" dataKey="records_added" name="Added that day" stroke="#3acade" strokeWidth={1.6} fill="transparent" activeDot={{ r: 3, strokeWidth: 0 }} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                ) : <EmptyChart text="No dated inventory records are available for this period." />}
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-border pt-3 text-[10px] text-muted">
                  <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-neon-green" /> Records added</span>
                  <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-neon-cyan" /> Cumulative inventory rows</span>
                  <span className="ml-auto">No deduplication or removed-asset history is available.</span>
                </div>
              </article>

              <article className="rounded-xl border border-border bg-panel p-4 sm:p-5 xl:col-span-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-sm font-semibold text-ink"><ShieldAlert className="h-4 w-4 text-neon-purple" /> Inventory risk labels</div>
                    <p className="mt-1 text-xs text-muted">Manual/inventory labels, not validated findings.</p>
                  </div>
                  <span className="rounded-md border border-border bg-panel-alt px-2 py-1 text-[10px] text-muted">{riskTotal.toLocaleString()} records</span>
                </div>
                <div className="relative mt-3 h-[168px]">
                  {hasRisk ? <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={riskData} dataKey="value" nameKey="name" innerRadius={49} outerRadius={70} paddingAngle={3} stroke="none" onClick={(entry) => { if (typeof entry.name === "string") setActiveRisk(entry.name); }}>
                        {riskData.map((entry) => <Cell key={entry.name} fill={riskColors[entry.name]} opacity={activeRisk && activeRisk !== entry.name ? 0.38 : 1} cursor="pointer" />)}
                      </Pie>
                      <Tooltip {...chartTooltip} formatter={(value, name) => [Number(value ?? 0).toLocaleString(), `${name ?? "Unknown"} inventory labels`]} />
                    </PieChart>
                  </ResponsiveContainer> : <div className="flex h-full items-center justify-center text-xs text-muted">No risk labels recorded.</div>}
                  <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                    <span className="text-xl font-semibold tabular-nums text-ink">{(activeRisk ? stats.risk_overview[activeRisk] ?? 0 : riskTotal).toLocaleString()}</span>
                    <span className="mt-0.5 text-[9px] uppercase tracking-[0.15em] text-muted">{activeRisk || "labelled"}</span>
                  </div>
                </div>
                <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-2 border-t border-border pt-3">
                  {riskData.map((entry) => (
                    <Link
                      key={entry.name}
                      href={`/assets?risk=${entry.name}`}
                      onMouseEnter={() => setActiveRisk(entry.name)}
                      onMouseLeave={() => setActiveRisk(null)}
                      className="flex items-center justify-between rounded-md px-1 py-1 text-xs transition hover:bg-panel-alt"
                    >
                      <span className="flex items-center gap-2 capitalize text-muted"><span className="h-2 w-2 rounded-full" style={{ backgroundColor: riskColors[entry.name] }} />{entry.name}</span>
                      <span className="font-medium tabular-nums text-ink">{entry.value.toLocaleString()}</span>
                    </Link>
                  ))}
                </div>
              </article>
            </section>

            <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <article className="rounded-xl border border-border bg-panel p-4 sm:p-5 xl:col-span-5">
                <div className="flex items-center gap-2 text-sm font-semibold text-ink"><Boxes className="h-4 w-4 text-neon-cyan" /> Asset classification</div>
                <p className="mt-1 text-xs text-muted">Stored rows grouped by source model. Some representations may overlap.</p>
                <div className="mt-4 h-[250px]">
                  {stats.asset_classification.some((item) => item.count > 0) ? <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={stats.asset_classification.filter((item) => item.count > 0)} layout="vertical" margin={{ top: 4, right: 14, bottom: 4, left: 12 }}>
                      <CartesianGrid stroke="rgb(var(--line) / 0.55)" strokeDasharray="3 5" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} tick={{ fill: "rgb(var(--muted))", fontSize: 10 }} axisLine={false} tickLine={false} />
                      <YAxis type="category" dataKey="category" width={118} tick={{ fill: "rgb(var(--muted))", fontSize: 10 }} axisLine={false} tickLine={false} />
                      <Tooltip {...chartTooltip} formatter={(value) => [Number(value ?? 0).toLocaleString(), "Records"]} />
                      <Bar dataKey="count" radius={[0, 5, 5, 0]} barSize={15}>
                        {stats.asset_classification.filter((item) => item.count > 0).map((item, index) => <Cell key={item.category} fill={chartPalette[index % chartPalette.length]} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer> : <EmptyChart text="No inventory categories have records yet." />}
                </div>
              </article>

              <article className="rounded-xl border border-border bg-panel p-4 sm:p-5 xl:col-span-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-ink"><Database className="h-4 w-4 text-neon-purple" /> Technology footprint</div>
                <p className="mt-1 text-xs text-muted">Stored technology associations by observed host record.</p>
                {stats.technology_summary.length ? (
                  <div className="mt-4 space-y-2">
                    {stats.technology_summary.slice(0, 7).map((technology, index) => (
                      <div key={`${technology.name}-${technology.category}`} className="rounded-lg border border-border/70 bg-panel-alt/45 px-3 py-2.5">
                        <div className="flex items-center justify-between gap-3">
                          <div className="min-w-0">
                            <div className="truncate text-xs font-semibold text-ink">{technology.name}{technology.version ? <span className="ml-1 font-normal text-muted">{technology.version}</span> : null}</div>
                            <div className="mt-0.5 truncate text-[10px] text-muted">{technology.category || "Uncategorized"}</div>
                          </div>
                          <div className="flex shrink-0 items-center gap-1 text-xs font-semibold tabular-nums text-ink"><span className="h-1.5 w-1.5 rounded-full" style={{ background: chartPalette[index % chartPalette.length] }} />{technology.host_count}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : <EmptyChart text="No technology records are available." />}
              </article>

              <article className="rounded-xl border border-border bg-panel p-4 sm:p-5 xl:col-span-3">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-sm font-semibold text-ink"><Activity className="h-4 w-4 text-neon-cyan" /> Recent activity</div>
                  <span className="text-[10px] text-muted">First-seen records &amp; jobs</span>
                </div>
                {stats.recent_activity.length ? (
                  <ol className="mt-4 space-y-3">
                    {stats.recent_activity.slice(0, 7).map((event, index) => {
                      const Icon = activityIcon(event.event_type);
                      return (
                        <li key={event.id} className="relative flex gap-3">
                          {index < Math.min(stats.recent_activity.length, 7) - 1 && <span className="absolute left-[13px] top-7 h-[calc(100%+2px)] w-px bg-border" />}
                          <span className="relative z-10 flex h-[27px] w-[27px] shrink-0 items-center justify-center rounded-full border border-border bg-panel-alt text-neon-cyan"><Icon className="h-3.5 w-3.5" /></span>
                          <div className="min-w-0 flex-1 pb-1">
                            <p className="truncate text-xs font-medium text-ink">{event.label}</p>
                            <p className="mt-0.5 truncate text-[10px] text-muted">{activityCopy(event)} · {event.project_name}</p>
                            <p className="mt-1 text-[10px] text-muted/80">{formatDate(event.timestamp)}</p>
                          </div>
                        </li>
                      );
                    })}
                  </ol>
                ) : <div className="mt-8 rounded-lg border border-dashed border-border px-4 py-6 text-center text-xs text-muted">No asset discoveries or scan history recorded.</div>}
              </article>
            </section>

            <section className="flex flex-col gap-3 rounded-xl border border-risk-medium/20 bg-risk-medium/5 px-4 py-3 sm:flex-row sm:items-center">
              <div className="flex items-center gap-2 text-xs font-semibold text-ink"><ShieldAlert className="h-4 w-4 text-risk-medium" /> Findings and posture scoring are not enabled</div>
              <p className="text-xs leading-5 text-muted">Risk labels above are inventory metadata. GhostScan does not yet store validated findings, confidence, remediation status, or a defensible security score.</p>
              <Link href="/assets" className="shrink-0 text-xs font-semibold text-neon-cyan underline underline-offset-4">Review inventory</Link>
            </section>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-[10px] text-muted">
              <span>Counts are sourced from records visible to your account.</span>
              <span className="inline-flex items-center gap-1"><ArrowUpRight className="h-3 w-3" />Scan submissions are disabled pending review; port and vulnerability probes remain out of scope.</span>
            </div>
          </>
        ) : null}
      </main>
    </AuthenticatedShell>
  );
}
