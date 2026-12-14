"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Globe, Server, Loader2, ShieldCheck, ShieldOff } from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { ProjectMembers } from "@/components/project-members";
import { ProjectTransfer } from "@/components/project-transfer";
import { ProjectScopeManager } from "@/components/project-scope";
import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { Project, Domain, Host, ScanJob } from "@/lib/types";

export default function ProjectDetailPage() {
  const params = useParams();
  const projectId = params?.id;
  const user = useAuthStore((s) => s.user);

  const [project, setProject] = useState<Project | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [hosts, setHosts] = useState<Host[]>([]);
  const [scans, setScans] = useState<ScanJob[]>([]);
  const [organizations, setOrganizations] = useState<{ id: number; name: string }[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [mappingError, setMappingError] = useState("");
  const [mappingBusy, setMappingBusy] = useState(false);
  const [loadError, setLoadError] = useState("");

  function loadAll() {
    if (!projectId) return;
    Promise.all([
      api.get(`/projects/${projectId}`), api.get(`/projects/${projectId}/domains`),
      api.get(`/projects/${projectId}/hosts`), api.get(`/projects/${projectId}/scans`),
    ]).then(([p, d, h, s]) => {
      setProject(p.data); setDomains(d.data); setHosts(h.data); setScans(s.data); setLoadError("");
    }).catch(() => {
      setProject(null); setLoadError("Unable to load project data. Check your permissions or connection.");
    });
  }

  useEffect(() => {
    loadAll();
    const interval = setInterval(loadAll, 4000); // poll for scan progress
    return () => clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  useEffect(() => {
    if (user?.role !== "admin") return;
    api.get("/organizations").then((r) => setOrganizations(r.data))
      .catch(() => setMappingError("Could not load organizations."));
  }, [user?.role]);

  async function assignOrganization(e: React.FormEvent) {
    e.preventDefault();
    if (!project || !organizationId) return;
    const org = organizations.find((o) => o.id === Number(organizationId));
    if (!org || !window.confirm(`Assign this project to ${org.name}? Organization reassignment is not supported.`)) return;
    setMappingBusy(true); setMappingError("");
    try {
      const response = await api.post(`/projects/${project.id}/organization`, { organization_id: Number(organizationId) });
      setProject(response.data);
    } catch (err: any) {
      setMappingError(typeof err?.response?.data?.detail === "string" ? err.response.data.detail : "Unable to assign organization.");
    } finally { setMappingBusy(false); }
  }

  if (!project) {
    return (
      <AuthenticatedShell>
        <main className="p-8 text-neon-green/50 font-mono">{loadError || "Loading project..."}</main>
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
              <ShieldCheck className="w-3.5 h-3.5" /> Authorization attested
            </span>
          ) : (
            <span className="flex items-center gap-1 text-xs font-mono text-risk-critical px-3 py-1.5 rounded-full border border-risk-critical/30">
              <ShieldOff className="w-3.5 h-3.5" /> Not Authorized
            </span>
          )}
        </div>

        <section className="glass rounded-xl p-6 space-y-3 text-sm font-mono">
          <h2 className="text-neon-green">Organization assignment</h2>
          <p className="text-neon-cyan">{project.organization_id ? `Assigned organization ID: ${project.organization_id}` : "Unassigned legacy project"}. Assignment is not full tenant isolation; global administrators retain access.</p>
          {user?.role === "admin" && project.organization_id === null && <form onSubmit={assignOrganization} className="flex flex-wrap gap-3 items-center">
            <label htmlFor="project-organization">Assign organization</label>
            <select id="project-organization" value={organizationId} onChange={(e) => setOrganizationId(e.target.value)} required className="bg-black border border-border rounded px-2 py-1 text-neon-green">
              <option value="">Select an organization</option>
              {organizations.map((org) => <option key={org.id} value={org.id}>{org.name}</option>)}
            </select>
            <button disabled={mappingBusy || !organizationId} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">{mappingBusy ? "Assigning…" : "Assign"}</button>
            <p>The project owner (user #{project.owner_id}) must already be a member. Organization reassignment is not supported.</p>
          </form>}
          {mappingError && <p role="alert" className="text-risk-critical">{mappingError}</p>}
        </section>

        {user?.role === "admin" && project.organization_id !== null && <ProjectTransfer project={project} onTransferred={setProject} />}

        <ProjectMembers projectId={project.id} organizationId={project.organization_id} isAdmin={user?.role === "admin"} />
        <ProjectScopeManager
          projectId={project.id}
          canManage={project.authorization_confirmed && project.status === "active" && (user?.role === "admin" || user?.role === "analyst")}
        />

        <div role="note" className="glass rounded-xl p-6 text-sm font-mono text-neon-cyan">
          Scope records are exact-host and time-bounded operator attestations. A separate pinned transport has synthetic unit tests, but it is not integrated with the worker or independently security-reviewed; distributed controls, egress filtering and controlled-service/adversarial tests are still missing. Scan submission remains disabled.
        </div>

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
