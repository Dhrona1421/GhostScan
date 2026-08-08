"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { motion } from "framer-motion";
import { Play, Globe, Server, Loader2, ShieldCheck, ShieldOff } from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { api } from "@/lib/api";
import { Project, Domain, Host, ScanJob } from "@/lib/types";

const SCAN_TYPES = [
  { value: "dns_lookup", label: "DNS Lookup" },
  { value: "ssl_inspection", label: "SSL Inspection" },
  { value: "http_fingerprint", label: "HTTP Fingerprint" },
  { value: "full_recon", label: "Full Recon" },
];

export default function ProjectDetailPage() {
  const params = useParams();
  const projectId = params?.id;

  const [project, setProject] = useState<Project | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [hosts, setHosts] = useState<Host[]>([]);
  const [scans, setScans] = useState<ScanJob[]>([]);
  const [target, setTarget] = useState("");
  const [scanType, setScanType] = useState("full_recon");
  const [error, setError] = useState<string | null>(null);

  function loadAll() {
    if (!projectId) return;
    api.get(`/projects/${projectId}`).then((r) => setProject(r.data));
    api.get(`/projects/${projectId}/domains`).then((r) => setDomains(r.data));
    api.get(`/projects/${projectId}/hosts`).then((r) => setHosts(r.data));
    api.get(`/projects/${projectId}/scans`).then((r) => setScans(r.data));
  }

  useEffect(() => {
    loadAll();
    const interval = setInterval(loadAll, 4000); // poll for scan progress
    return () => clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  async function launchScan(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.post(`/projects/${projectId}/scans`, { scan_type: scanType, target });
      setTarget("");
      loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to launch scan");
    }
  }

  if (!project) {
    return (
      <AuthenticatedShell>
        <main className="p-8 text-neon-green/50 font-mono">Loading project...</main>
      </AuthenticatedShell>
    );
  }

  return (
    <AuthenticatedShell>
      <main className="p-8 max-w-6xl mx-auto space-y-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="font-mono text-2xl text-neon-green text-glow">{project.name}</h1>
            <p className="text-sm text-neon-green/50 font-mono mt-1">{project.description}</p>
          </div>
          {project.authorization_confirmed ? (
            <span className="flex items-center gap-1 text-xs font-mono text-neon-green px-3 py-1.5 rounded-full border border-neon-green/30">
              <ShieldCheck className="w-3.5 h-3.5" /> Authorized
            </span>
          ) : (
            <span className="flex items-center gap-1 text-xs font-mono text-risk-critical px-3 py-1.5 rounded-full border border-risk-critical/30">
              <ShieldOff className="w-3.5 h-3.5" /> Not Authorized
            </span>
          )}
        </div>

        <motion.form
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          onSubmit={launchScan}
          className="glass rounded-xl p-6 flex flex-col md:flex-row gap-3 md:items-end"
        >
          <div className="flex-1">
            <label className="text-xs font-mono text-neon-green/60">TARGET (domain/IP in scope)</label>
            <input
              required
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              placeholder="lab.example.test"
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green"
            />
          </div>
          <div>
            <label className="text-xs font-mono text-neon-green/60">SCAN TYPE</label>
            <select
              value={scanType}
              onChange={(e) => setScanType(e.target.value)}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green"
            >
              {SCAN_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={!project.authorization_confirmed}
            className="flex items-center gap-2 px-4 py-2 rounded-md bg-neon-cyan/10 border border-neon-cyan text-neon-cyan font-mono text-sm hover:shadow-glow-cyan transition disabled:opacity-40"
          >
            <Play className="w-4 h-4" />
            Launch Scan
          </button>
        </motion.form>
        {error && <p className="text-xs text-risk-critical font-mono -mt-4">{error}</p>}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="glass rounded-xl p-6">
            <div className="flex items-center gap-2 mb-4 text-neon-green">
              <Globe className="w-4 h-4" />
              <h2 className="font-mono text-sm uppercase tracking-widest">Domains</h2>
            </div>
            <div className="space-y-2 text-sm font-mono">
              {domains.map((d) => (
                <div key={d.id} className="px-3 py-2 rounded-md bg-black/30 border border-border">
                  <div className="text-neon-green">{d.name}</div>
                  {d.dns_records?.A && (
                    <div className="text-xs text-neon-cyan/60 mt-1">A: {d.dns_records.A.join(", ")}</div>
                  )}
                </div>
              ))}
              {domains.length === 0 && <p className="text-neon-green/30">No domains discovered yet.</p>}
            </div>
          </div>

          <div className="glass rounded-xl p-6">
            <div className="flex items-center gap-2 mb-4 text-neon-purple">
              <Server className="w-4 h-4" />
              <h2 className="font-mono text-sm uppercase tracking-widest">Hosts</h2>
            </div>
            <div className="space-y-2 text-sm font-mono">
              {hosts.map((h) => (
                <div key={h.id} className="px-3 py-2 rounded-md bg-black/30 border border-border">
                  <div className="text-neon-green">
                    {h.ip_address} {h.hostname && <span className="text-neon-cyan/60">({h.hostname})</span>}
                  </div>
                  {h.technologies?.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-1">
                      {h.technologies.map((t) => (
                        <span key={t.id} className="text-[10px] px-1.5 py-0.5 rounded bg-neon-purple/10 text-neon-purple border border-neon-purple/30">
                          {t.name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {hosts.length === 0 && <p className="text-neon-green/30">No hosts discovered yet.</p>}
            </div>
          </div>
        </div>

        <div className="glass rounded-xl p-6">
          <h2 className="font-mono text-sm uppercase tracking-widest text-neon-green mb-4">Scan Jobs</h2>
          <div className="space-y-2">
            {scans.map((job) => (
              <div key={job.id} className="px-3 py-2 rounded-md bg-black/30 border border-border">
                <div className="flex items-center justify-between text-sm font-mono">
                  <span className="text-neon-green">{job.scan_type}</span>
                  <span className="text-neon-cyan/70">{job.target}</span>
                  <span className="flex items-center gap-1 text-xs">
                    {job.status === "running" && <Loader2 className="w-3 h-3 animate-spin text-neon-purple" />}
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
                  </span>
                </div>
                <div className="w-full h-1.5 bg-black/50 rounded-full mt-2 overflow-hidden">
                  <div
                    className="h-full bg-neon-green transition-all duration-500"
                    style={{ width: `${job.progress}%` }}
                  />
                </div>
              </div>
            ))}
            {scans.length === 0 && <p className="text-neon-green/30 font-mono text-sm">No scan jobs yet.</p>}
          </div>
        </div>
      </main>
    </AuthenticatedShell>
  );
}
