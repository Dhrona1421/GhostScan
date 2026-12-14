"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowUpRight,
  Boxes,
  FileUp,
  ChevronRight,
  CircleDot,
  Clock3,
  Globe,
  Plus,
  Search,
  Server,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { api, getApiErrorMessage } from "@/lib/api";
import { useAuthStore } from "@/lib/auth-store";
import { Asset, Domain, Host, Project } from "@/lib/types";

type InventorySource = "domain" | "host" | "asset";
type InventoryKind = "domain" | "subdomain" | "host" | "ip_address" | "url" | "service";
type RiskLevel = "info" | "low" | "medium" | "high" | "critical";
type ProfileTab = "overview" | "dns" | "tls" | "http" | "technologies" | "findings" | "history" | "relationships";

type InventoryEntry = {
  id: string;
  source: InventorySource;
  sourceId: number;
  kind: InventoryKind;
  value: string;
  detail: string;
  risk: RiskLevel;
  firstSeen: string;
  raw: Domain | Host | Asset;
};

const kindLabels: Record<InventoryKind, string> = {
  domain: "Root domain",
  subdomain: "Subdomain",
  host: "Host",
  ip_address: "IP address",
  url: "Web URL",
  service: "Service",
};
const riskTone: Record<RiskLevel, string> = {
  critical: "border-risk-critical/25 bg-risk-critical/10 text-risk-critical",
  high: "border-risk-high/25 bg-risk-high/10 text-risk-high",
  medium: "border-risk-medium/25 bg-risk-medium/10 text-risk-medium",
  low: "border-risk-low/25 bg-risk-low/10 text-risk-low",
  info: "border-border bg-panel-alt text-muted",
};
const tabs: ProfileTab[] = ["overview", "dns", "tls", "http", "technologies", "findings", "history", "relationships"];

function formatDate(value: string) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "Date unavailable" : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(parsed);
}

function pretty(value: unknown) {
  return JSON.stringify(value, null, 2);
}

function buildInventory(domains: Domain[], hosts: Host[], assets: Asset[]): InventoryEntry[] {
  const items: InventoryEntry[] = [
    ...domains.map((domain): InventoryEntry => ({
      id: `domain-${domain.id}`,
      source: "domain",
      sourceId: domain.id,
      kind: domain.is_root ? "domain" : "subdomain",
      value: domain.name,
      detail: domain.is_root ? "Root domain record" : "Discovered subdomain record",
      risk: "info",
      firstSeen: domain.discovered_at,
      raw: domain,
    })),
    ...hosts.map((host): InventoryEntry => ({
      id: `host-${host.id}`,
      source: "host",
      sourceId: host.id,
      kind: "host",
      value: host.hostname || host.ip_address,
      detail: host.hostname ? host.ip_address : (host.web_server || "Host record"),
      risk: host.risk_level,
      firstSeen: host.discovered_at,
      raw: host,
    })),
    ...assets.map((asset): InventoryEntry => ({
      id: `asset-${asset.id}`,
      source: "asset",
      sourceId: asset.id,
      kind: asset.asset_type,
      value: asset.value,
      detail: asset.tags?.join(" · ") || "Generic inventory record",
      risk: asset.risk_level,
      firstSeen: asset.created_at,
      raw: asset,
    })),
  ];
  return items.sort((a, b) => new Date(b.firstSeen).getTime() - new Date(a.firstSeen).getTime());
}

function RecordJson({ title, value }: { title: string; value: unknown }) {
  if (!value || (typeof value === "object" && Object.keys(value as object).length === 0)) {
    return <p className="rounded-lg border border-dashed border-border px-3 py-5 text-xs text-muted">No {title.toLowerCase()} has been recorded for this asset.</p>;
  }
  return <section>
    <h4 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">{title}</h4>
    <pre className="max-h-64 overflow-auto rounded-lg border border-border bg-panel-alt p-3 font-mono text-[11px] leading-5 text-ink">{pretty(value)}</pre>
  </section>;
}

export default function AssetsPage() {
  const user = useAuthStore((state) => state.user);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [hosts, setHosts] = useState<Host[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [loadingInventory, setLoadingInventory] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [riskFilter, setRiskFilter] = useState("all");
  const [selected, setSelected] = useState<InventoryEntry | null>(null);
  const [activeTab, setActiveTab] = useState<ProfileTab>("overview");
  const [showCreate, setShowCreate] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const importInput = useRef<HTMLInputElement | null>(null);
  const [assetType, setAssetType] = useState<Asset["asset_type"]>("domain");
  const [assetValue, setAssetValue] = useState("");
  const [assetTags, setAssetTags] = useState("");
  const [assetNotes, setAssetNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const inventoryRequest = useRef(0);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const queryType = params.get("type");
    const queryRisk = params.get("risk");
    const validTypes = ["all", "domain", "subdomain", "host", "ip_address", "url", "service"];
    const validRisks = ["all", "info", "low", "medium", "high", "critical"];
    if (queryType && validTypes.includes(queryType)) setTypeFilter(queryType);
    if (queryRisk && validRisks.includes(queryRisk)) setRiskFilter(queryRisk);
    const requestedProject = Number(params.get("project"));
    api.get<Project[]>("/projects")
      .then((response) => {
        setProjects(response.data);
        const selectedProject = response.data.find((project) => project.id === requestedProject) || response.data[0];
        setProjectId(selectedProject?.id ?? null);
      })
      .catch(() => setError("Projects could not be loaded. Check your connection and access."))
      .finally(() => setLoadingProjects(false));
  }, []);

  const loadInventory = useCallback(async (id: number) => {
    const requestId = ++inventoryRequest.current;
    setLoadingInventory(true);
    setError("");
    setDomains([]);
    setHosts([]);
    setAssets([]);
    setSelected(null);
    try {
      const [domainResponse, hostResponse, assetResponse] = await Promise.all([
        api.get<Domain[]>(`/projects/${id}/domains`),
        api.get<Host[]>(`/projects/${id}/hosts`),
        api.get<Asset[]>(`/projects/${id}/assets`),
      ]);
      if (requestId !== inventoryRequest.current) return;
      setDomains(domainResponse.data);
      setHosts(hostResponse.data);
      setAssets(assetResponse.data);
    } catch {
      if (requestId !== inventoryRequest.current) return;
      setError("Inventory records could not be loaded for this project. Verify project access and retry.");
    } finally {
      if (requestId === inventoryRequest.current) setLoadingInventory(false);
    }
  }, []);

  useEffect(() => {
    if (projectId !== null) void loadInventory(projectId);
    else { setDomains([]); setHosts([]); setAssets([]); }
  }, [projectId, loadInventory]);

  const inventory = useMemo(() => buildInventory(domains, hosts, assets), [domains, hosts, assets]);
  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return inventory.filter((item) => {
      const matchesType = typeFilter === "all" || item.kind === typeFilter;
      const matchesRisk = riskFilter === "all" || item.risk === riskFilter;
      const matchesText = !needle || `${item.value} ${item.detail} ${item.kind}`.toLowerCase().includes(needle);
      return matchesType && matchesRisk && matchesText;
    });
  }, [inventory, query, riskFilter, typeFilter]);

  const selectedDomain = selected?.source === "domain" ? selected.raw as Domain : null;
  const selectedHost = selected?.source === "host" ? selected.raw as Host : null;
  const selectedAsset = selected?.source === "asset" ? selected.raw as Asset : null;
  const canEdit = user?.role === "admin" || user?.role === "analyst";

  async function createAsset(event: React.FormEvent) {
    event.preventDefault();
    if (projectId === null || !assetValue.trim()) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      await api.post(`/projects/${projectId}/assets`, {
        asset_type: assetType,
        value: assetValue.trim(),
        tags: assetTags.split(",").map((tag) => tag.trim()).filter(Boolean),
        notes: assetNotes.trim() || null,
        risk_level: "info",
      });
      setAssetValue("");
      setAssetTags("");
      setAssetNotes("");
      setShowCreate(false);
      setMessage("Inventory record added.");
      await loadInventory(projectId);
    } catch (cause: any) {
      setError(typeof cause?.response?.data?.detail === "string" ? cause.response.data.detail : "Could not add the inventory record.");
    } finally {
      setSaving(false);
    }
  }

  function chooseImportFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0] ?? null;
    setError("");
    if (file && file.size > 1_048_576) {
      event.currentTarget.value = "";
      setImportFile(null);
      setError("CSV files must be no larger than 1 MiB.");
      return;
    }
    setImportFile(file);
  }

  async function importAssets(event: React.FormEvent) {
    event.preventDefault();
    if (projectId === null || !importFile) return;
    setImporting(true);
    setError("");
    setMessage("");
    try {
      const formData = new FormData();
      formData.append("file", importFile);
      const response = await api.post<{ created: number; duplicates_skipped: number }>(
        `/projects/${projectId}/assets/import`,
        formData,
      );
      setImportFile(null);
      if (importInput.current) importInput.current.value = "";
      setShowImport(false);
      setMessage(`Import complete: ${response.data.created} added, ${response.data.duplicates_skipped} exact duplicates skipped.`);
      await loadInventory(projectId);
    } catch (cause) {
      setError(getApiErrorMessage(cause, "Could not import this CSV. Check its format and try again."));
    } finally {
      setImporting(false);
    }
  }

  async function deleteSelectedAsset() {
    if (!selectedAsset || projectId === null) return;
    if (!window.confirm(`Remove the inventory record “${selectedAsset.value}”? This cannot be undone.`)) return;
    setSaving(true);
    setError("");
    try {
      await api.delete(`/projects/${projectId}/assets/${selectedAsset.id}`);
      setSelected(null);
      setMessage("Inventory record removed.");
      await loadInventory(projectId);
    } catch {
      setError("Could not remove this record. It may have already been deleted or your permission changed.");
    } finally {
      setSaving(false);
    }
  }

  function selectEntry(entry: InventoryEntry) {
    setSelected(entry);
    setActiveTab("overview");
  }

  const selectedDomainParent = selectedDomain?.parent_domain_id
    ? domains.find((domain) => domain.id === selectedDomain.parent_domain_id)
    : null;
  const selectedDomainChildren = selectedDomain ? domains.filter((domain) => domain.parent_domain_id === selectedDomain.id) : [];
  const selectedDomainHosts = selectedDomain ? hosts.filter((host) => host.domain_id === selectedDomain.id) : [];
  const selectedHostDomain = selectedHost ? domains.find((domain) => domain.id === selectedHost.domain_id) : null;

  return (
    <AuthenticatedShell>
      <main className="mx-auto w-full max-w-[1500px] space-y-5 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-neon-cyan/20 bg-neon-cyan/5 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-neon-cyan">
              <Boxes className="h-3 w-3" /> Inventory explorer
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-[28px]">Asset inventory</h1>
            <p className="mt-1.5 text-sm text-muted">Search stored domains, hosts, and manually tracked asset records by project.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="asset-project" className="sr-only">Project</label>
            <select
              id="asset-project"
              value={projectId ?? ""}
              disabled={loadingProjects || projects.length === 0 || importing || saving}
              onChange={(event) => { setProjectId(Number(event.target.value)); setSelected(null); }}
              className="h-10 min-w-[190px] rounded-lg border border-border bg-panel px-3 text-xs font-medium text-ink outline-none focus:border-neon-cyan"
            >
              {loadingProjects && <option value="">Loading projects…</option>}
              {!loadingProjects && projects.length === 0 && <option value="">No projects</option>}
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            {canEdit && <>
              <button type="button" onClick={() => { setShowImport((open) => !open); setShowCreate(false); }} disabled={projectId === null} className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-panel px-3.5 text-xs font-semibold text-ink transition hover:bg-panel-alt disabled:opacity-50"><FileUp className="h-4 w-4" />Import CSV</button>
              <button type="button" onClick={() => { setShowCreate((open) => !open); setShowImport(false); }} disabled={projectId === null} className="inline-flex h-10 items-center gap-2 rounded-lg bg-neon-green px-3.5 text-xs font-semibold text-void transition hover:opacity-90 disabled:opacity-50"><Plus className="h-4 w-4" />Add record</button>
            </>}
          </div>
        </section>

        {error && <div role="alert" className="flex items-center justify-between gap-3 rounded-lg border border-risk-critical/25 bg-risk-critical/5 px-4 py-3 text-xs text-risk-critical"><span>{error}</span><button type="button" onClick={() => projectId !== null && void loadInventory(projectId)} className="font-semibold underline">Retry</button></div>}
        {message && <div role="status" className="flex items-center justify-between gap-3 rounded-lg border border-risk-low/25 bg-risk-low/5 px-4 py-3 text-xs text-risk-low"><span>{message}</span><button type="button" onClick={() => setMessage("")} aria-label="Dismiss notification"><X className="h-3.5 w-3.5" /></button></div>}

        {showCreate && canEdit && (
          <form onSubmit={createAsset} className="rounded-xl border border-border bg-panel p-4 shadow-sm sm:p-5">
            <div className="mb-4 flex items-start justify-between gap-4">
              <div><h2 className="text-sm font-semibold text-ink">Add an inventory record</h2><p className="mt-1 text-xs text-muted">This creates a manually entered asset row; it does not run a scan.</p></div>
              <button type="button" onClick={() => setShowCreate(false)} aria-label="Close form" className="rounded-md p-1.5 text-muted hover:bg-panel-alt hover:text-ink"><X className="h-4 w-4" /></button>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div><label htmlFor="asset-kind" className="mb-1.5 block text-[11px] font-medium text-muted">Record type</label><select id="asset-kind" value={assetType} onChange={(event) => setAssetType(event.target.value as Asset["asset_type"])} className="h-10 w-full rounded-lg border border-border bg-panel-alt px-3 text-xs text-ink"><option value="domain">Domain</option><option value="subdomain">Subdomain</option><option value="ip_address">IP address</option><option value="url">Web URL</option><option value="service">Service</option></select></div>
              <div><label htmlFor="asset-value" className="mb-1.5 block text-[11px] font-medium text-muted">Value</label><input id="asset-value" required maxLength={512} value={assetValue} onChange={(event) => setAssetValue(event.target.value)} placeholder="portal.example.com" className="h-10 w-full rounded-lg border border-border bg-panel-alt px-3 text-xs text-ink placeholder:text-muted/70" /></div>
              <div><label htmlFor="asset-tags" className="mb-1.5 block text-[11px] font-medium text-muted">Tags (comma-separated)</label><input id="asset-tags" value={assetTags} onChange={(event) => setAssetTags(event.target.value)} placeholder="production, public" className="h-10 w-full rounded-lg border border-border bg-panel-alt px-3 text-xs text-ink placeholder:text-muted/70" /></div>
            </div>
            <div className="mt-3"><label htmlFor="asset-notes" className="mb-1.5 block text-[11px] font-medium text-muted">Notes</label><textarea id="asset-notes" rows={2} maxLength={4000} value={assetNotes} onChange={(event) => setAssetNotes(event.target.value)} placeholder="Ownership context or analyst notes" className="w-full resize-y rounded-lg border border-border bg-panel-alt px-3 py-2 text-xs text-ink placeholder:text-muted/70" /></div>
            <div className="mt-4 flex justify-end gap-2"><button type="button" onClick={() => setShowCreate(false)} className="rounded-lg border border-border px-3 py-2 text-xs font-medium text-muted hover:bg-panel-alt">Cancel</button><button type="submit" disabled={saving || !assetValue.trim()} className="rounded-lg bg-neon-green px-3.5 py-2 text-xs font-semibold text-void disabled:opacity-50">{saving ? "Saving…" : "Add record"}</button></div>
          </form>
        )}

        {showImport && canEdit && (
          <form onSubmit={importAssets} className="rounded-xl border border-border bg-panel p-4 shadow-sm sm:p-5">
            <div className="mb-4 flex items-start justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-ink">Import a CSV inventory</h2>
                <p className="mt-1 max-w-2xl text-xs leading-5 text-muted">Imports static generic inventory records only. It does not create authorization scope, run DNS/TLS/HTTP checks, or contact any target. Imports are limited to 1 MiB and 1,000 rows.</p>
              </div>
              <button type="button" disabled={importing} onClick={() => { setShowImport(false); setImportFile(null); if (importInput.current) importInput.current.value = ""; }} aria-label="Close import form" className="rounded-md p-1.5 text-muted hover:bg-panel-alt hover:text-ink disabled:opacity-50"><X className="h-4 w-4" /></button>
            </div>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="min-w-0 flex-1">
                <label htmlFor="inventory-csv" className="mb-1.5 block text-[11px] font-medium text-muted">CSV file (UTF-8)</label>
                <input ref={importInput} id="inventory-csv" type="file" accept=".csv,text/csv" onChange={chooseImportFile} disabled={importing} aria-describedby="inventory-csv-help" className="block w-full rounded-lg border border-border bg-panel-alt px-3 py-2 text-xs text-ink file:mr-3 file:rounded-md file:border-0 file:bg-panel file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-ink disabled:opacity-50" />
                <p id="inventory-csv-help" className="mt-1.5 text-[10px] text-muted">Required columns: <code>asset_type</code>, <code>value</code>. Optional: <code>tags</code> (separate tags with |), <code>notes</code>, <code>risk_level</code>. Exact duplicate type/value pairs are skipped.</p>
              </div>
              <div className="flex items-center gap-2">
                <a href="/inventory-import-template.csv" download className="rounded-lg border border-border px-3 py-2.5 text-xs font-medium text-muted hover:bg-panel-alt hover:text-ink">Download template</a>
                <button type="submit" disabled={importing || !importFile || projectId === null} className="inline-flex items-center gap-2 rounded-lg bg-neon-green px-3.5 py-2.5 text-xs font-semibold text-void disabled:opacity-50"><FileUp className="h-3.5 w-3.5" />{importing ? "Importing…" : "Import records"}</button>
              </div>
            </div>
          </form>
        )}

        {loadingProjects ? (
          <div className="skeleton h-96" />
        ) : projects.length === 0 ? (
          <section className="rounded-xl border border-dashed border-border bg-panel p-10 text-center">
            <Boxes className="mx-auto h-8 w-8 text-neon-cyan" />
            <h2 className="mt-4 text-base font-semibold text-ink">No accessible projects</h2>
            <p className="mx-auto mt-2 max-w-md text-sm text-muted">Create or join an authorized project before browsing its asset records.</p>
            <Link href="/projects" className="mt-5 inline-flex rounded-lg bg-neon-green px-4 py-2.5 text-xs font-semibold text-void">View projects</Link>
          </section>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                { label: "Inventory rows", value: inventory.length, icon: Boxes },
                { label: "Domains", value: domains.filter((item) => item.is_root).length, icon: Globe },
                { label: "Subdomains", value: domains.filter((item) => !item.is_root).length, icon: CircleDot },
                { label: "Hosts", value: hosts.length, icon: Server },
              ].map((stat) => <div key={stat.label} className="flex items-center gap-3 rounded-xl border border-border bg-panel px-3.5 py-3"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-neon-cyan/10 text-neon-cyan"><stat.icon className="h-4 w-4" /></span><div><div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">{stat.label}</div><div className="mt-0.5 text-lg font-semibold tabular-nums text-ink">{loadingInventory ? "—" : stat.value.toLocaleString()}</div></div></div>)}
            </div>

            <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <div className="overflow-hidden rounded-xl border border-border bg-panel xl:col-span-8">
                <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center">
                  <div className="relative min-w-0 flex-1"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" /><label htmlFor="asset-search" className="sr-only">Search inventory</label><input id="asset-search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search names, tags, notes…" className="h-10 w-full rounded-lg border border-border bg-panel-alt pl-9 pr-3 text-xs text-ink placeholder:text-muted/75" /></div>
                  <div className="flex gap-2">
                    <label htmlFor="asset-type-filter" className="sr-only">Filter by type</label><select id="asset-type-filter" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)} className="h-10 rounded-lg border border-border bg-panel-alt px-2.5 text-xs text-ink"><option value="all">All types</option><option value="domain">Root domains</option><option value="subdomain">Subdomains</option><option value="host">Hosts</option><option value="ip_address">IP assets</option><option value="url">Web URLs</option><option value="service">Services</option></select>
                    <label htmlFor="asset-risk-filter" className="sr-only">Filter by risk label</label><select id="asset-risk-filter" value={riskFilter} onChange={(event) => setRiskFilter(event.target.value)} className="h-10 rounded-lg border border-border bg-panel-alt px-2.5 text-xs text-ink"><option value="all">All risk labels</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option><option value="info">Info</option></select>
                  </div>
                </div>
                <div className="flex items-center justify-between px-4 py-2.5 text-[10px] text-muted"><span>{loadingInventory ? "Loading inventory…" : `${visible.length.toLocaleString()} of ${inventory.length.toLocaleString()} records`}</span><span>Risk labels are not validated findings</span></div>
                <div className="max-h-[660px] overflow-auto">
                  <table className="w-full min-w-[660px] border-collapse text-left">
                    <thead className="sticky top-0 z-10 bg-panel-alt text-[10px] font-semibold uppercase tracking-[0.12em] text-muted"><tr><th className="px-4 py-3">Asset</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Risk label</th><th className="px-4 py-3">First seen</th><th className="w-8 px-2 py-3" /></tr></thead>
                    <tbody className="divide-y divide-border/70">
                      {loadingInventory ? Array.from({ length: 8 }).map((_, index) => <tr key={index}><td className="px-4 py-4" colSpan={5}><div className="skeleton h-5 w-full" /></td></tr>) : visible.map((entry) => (
                        <tr key={entry.id} className={`group cursor-pointer transition hover:bg-panel-alt/70 ${selected?.id === entry.id ? "bg-neon-cyan/5" : ""}`}>
                          <td className="max-w-[320px] px-4 py-3.5"><button type="button" onClick={() => selectEntry(entry)} className="block max-w-full text-left"><span className="block truncate text-xs font-semibold text-ink group-hover:text-neon-cyan">{entry.value}</span><span className="mt-1 block truncate text-[10px] text-muted">{entry.detail}</span></button></td>
                          <td className="px-4 py-3.5"><span className="rounded-md border border-border bg-panel-alt px-2 py-1 text-[10px] font-medium text-muted">{kindLabels[entry.kind]}</span></td>
                          <td className="px-4 py-3.5"><span className={`rounded-md border px-2 py-1 text-[10px] font-semibold capitalize ${riskTone[entry.risk]}`}>{entry.risk}</span></td>
                          <td className="whitespace-nowrap px-4 py-3.5 text-[10px] text-muted">{formatDate(entry.firstSeen)}</td>
                          <td className="px-2 py-3.5"><ChevronRight className="h-3.5 w-3.5 text-muted transition group-hover:translate-x-0.5 group-hover:text-neon-cyan" /></td>
                        </tr>
                      ))}
                      {!loadingInventory && visible.length === 0 && <tr><td colSpan={5} className="px-6 py-14 text-center"><div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-panel-alt text-muted"><Search className="h-4 w-4" /></div><p className="mt-3 text-sm font-medium text-ink">No matching records</p><p className="mt-1 text-xs text-muted">Change the search or filters, or add an inventory record.</p></td></tr>}
                    </tbody>
                  </table>
                </div>
              </div>

              <aside className="rounded-xl border border-border bg-panel xl:col-span-4" aria-label="Asset profile">
                {!selected ? (
                  <div className="flex min-h-[360px] flex-col items-center justify-center px-8 text-center">
                    <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-neon-cyan/20 bg-neon-cyan/5 text-neon-cyan"><ArrowUpRight className="h-5 w-5" /></div>
                    <h2 className="mt-4 text-sm font-semibold text-ink">Asset profile</h2>
                    <p className="mt-1.5 max-w-xs text-xs leading-5 text-muted">Select a row to inspect stored DNS, TLS, HTTP, technology, history, and relationship metadata.</p>
                  </div>
                ) : (
                  <>
                    <div className="border-b border-border p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0"><span className="text-[10px] font-semibold uppercase tracking-[0.13em] text-neon-cyan">{kindLabels[selected.kind]}</span><h2 className="mt-1 break-all text-sm font-semibold text-ink">{selected.value}</h2><p className="mt-1 text-[10px] text-muted">Record #{selected.sourceId} · first seen {formatDate(selected.firstSeen)}</p></div>
                        <button type="button" onClick={() => setSelected(null)} aria-label="Close asset profile" className="rounded-md p-1.5 text-muted hover:bg-panel-alt hover:text-ink"><X className="h-4 w-4" /></button>
                      </div>
                      <div className="mt-3 flex items-center justify-between"><span className={`rounded-md border px-2 py-1 text-[10px] font-semibold capitalize ${riskTone[selected.risk]}`}>{selected.risk} inventory label</span>{selectedAsset && canEdit && <button type="button" onClick={() => void deleteSelectedAsset()} disabled={saving} className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] font-medium text-risk-critical hover:bg-risk-critical/10 disabled:opacity-50"><Trash2 className="h-3 w-3" />Remove</button>}</div>
                    </div>
                    <div className="flex gap-1 overflow-x-auto border-b border-border px-3 py-2" role="tablist" aria-label="Asset profile sections">
                      {tabs.map((tab) => <button key={tab} type="button" role="tab" aria-selected={activeTab === tab} onClick={() => setActiveTab(tab)} className={`shrink-0 rounded-md px-2 py-1.5 text-[10px] font-medium capitalize transition ${activeTab === tab ? "bg-neon-cyan/10 text-neon-cyan" : "text-muted hover:bg-panel-alt hover:text-ink"}`}>{tab}</button>)}
                    </div>
                    <div className="max-h-[600px] space-y-4 overflow-y-auto p-4 text-xs">
                      {activeTab === "overview" && <>
                        <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
                          <div><dt className="text-[10px] text-muted">Source</dt><dd className="mt-1 font-medium capitalize text-ink">{selected.source} record</dd></div>
                          <div><dt className="text-[10px] text-muted">Project</dt><dd className="mt-1 truncate font-medium text-ink">{projects.find((project) => project.id === projectId)?.name}</dd></div>
                          {selectedHost && <><div><dt className="text-[10px] text-muted">IP address</dt><dd className="mt-1 break-all font-mono text-ink">{selectedHost.ip_address}</dd></div><div><dt className="text-[10px] text-muted">Web server</dt><dd className="mt-1 break-all text-ink">{selectedHost.web_server || "Not recorded"}</dd></div></>}
                          {selectedDomain && <div><dt className="text-[10px] text-muted">Domain role</dt><dd className="mt-1 text-ink">{selectedDomain.is_root ? "Root" : "Subdomain"}</dd></div>}
                        </dl>
                        {selectedHost?.technologies.length ? <section><h4 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">Detected technologies</h4><div className="flex flex-wrap gap-1.5">{selectedHost.technologies.map((technology) => <span key={technology.id} className="rounded-md border border-neon-purple/20 bg-neon-purple/5 px-2 py-1 text-[10px] text-neon-purple">{technology.name}{technology.version ? ` ${technology.version}` : ""}</span>)}</div></section> : null}
                        {selectedAsset?.tags?.length ? <section><h4 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">Tags</h4><div className="flex flex-wrap gap-1.5">{selectedAsset.tags.map((tag) => <span key={tag} className="rounded-full bg-panel-alt px-2 py-1 text-[10px] text-muted">{tag}</span>)}</div></section> : null}
                        {selectedAsset?.notes && <section><h4 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">Analyst notes</h4><p className="rounded-lg border border-border bg-panel-alt/50 p-3 leading-5 text-ink">{selectedAsset.notes}</p></section>}
                        <p className="rounded-lg border border-risk-medium/20 bg-risk-medium/5 p-3 text-[10px] leading-4 text-muted">An inventory risk label does not imply a confirmed vulnerability.</p>
                      </>}
                      {activeTab === "dns" && (selectedDomain ? <RecordJson title="DNS records" value={selectedDomain.dns_records} /> : <p className="text-muted">This record has no DNS fields in the current model.</p>)}
                      {activeTab === "tls" && (selectedDomain ? <RecordJson title="TLS certificate metadata" value={selectedDomain.ssl_certificate} /> : <p className="text-muted">TLS metadata has not been recorded for this asset.</p>)}
                      {activeTab === "http" && (selectedHost ? <RecordJson title="HTTP response headers" value={selectedHost.http_headers} /> : <p className="text-muted">HTTP response metadata has not been recorded for this asset.</p>)}
                      {activeTab === "technologies" && (selectedHost ? <RecordJson title="Associated technologies" value={selectedHost.technologies.map((technology) => ({ name: technology.name, category: technology.category, version: technology.version }))} /> : <p className="text-muted">No technology associations are available for this record.</p>)}
                      {activeTab === "findings" && <div className="rounded-lg border border-dashed border-border p-4"><div className="flex items-center gap-2 text-xs font-semibold text-ink"><ShieldAlert className="h-4 w-4 text-neon-purple" />Findings are not modeled yet</div><p className="mt-2 text-[11px] leading-5 text-muted">GhostScan does not currently store validated findings, confidence, evidence, remediation, or finding history. No vulnerability status is inferred from this asset&apos;s inventory risk label.</p></div>}
                      {activeTab === "history" && <div className="space-y-3"><div className="flex items-start gap-3"><span className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-full bg-neon-cyan/10 text-neon-cyan"><Clock3 className="h-3 w-3" /></span><div><p className="font-medium text-ink">First recorded</p><p className="mt-1 text-[10px] text-muted">{formatDate(selected.firstSeen)}</p></div></div><p className="rounded-lg border border-border bg-panel-alt/50 p-3 text-[10px] leading-4 text-muted">Property-change and removed-asset history is not stored yet. This is the first-seen timestamp from the current inventory model, not a change log.</p></div>}
                      {activeTab === "relationships" && <div className="space-y-3">
                        {selectedDomain && <>
                          {selectedDomainParent && <div className="rounded-lg border border-border p-3"><p className="text-[10px] text-muted">Parent domain</p><p className="mt-1 font-medium text-ink">{selectedDomainParent.name}</p></div>}
                          {selectedDomainChildren.map((child) => <div key={child.id} className="rounded-lg border border-border p-3"><p className="text-[10px] text-muted">Child domain</p><p className="mt-1 font-medium text-ink">{child.name}</p></div>)}
                          {selectedDomainHosts.map((host) => <div key={host.id} className="rounded-lg border border-border p-3"><p className="text-[10px] text-muted">Associated host record</p><p className="mt-1 font-medium text-ink">{host.hostname || host.ip_address}</p></div>)}
                          {!selectedDomainParent && selectedDomainChildren.length === 0 && selectedDomainHosts.length === 0 && <p className="rounded-lg border border-dashed border-border p-4 text-muted">No stored domain or host relationships.</p>}
                        </>}
                        {selectedHost && (selectedHostDomain ? <div className="rounded-lg border border-border p-3"><p className="text-[10px] text-muted">Associated domain</p><p className="mt-1 font-medium text-ink">{selectedHostDomain.name}</p></div> : <p className="rounded-lg border border-dashed border-border p-4 text-muted">No domain relationship is stored for this host.</p>)}
                        {selectedAsset && <p className="rounded-lg border border-dashed border-border p-4 text-muted">The generic asset record has no relationship edges in the current data model.</p>}
                      </div>}
                    </div>
                  </>
                )}
              </aside>
            </section>

            <p className="flex items-start gap-2 text-[10px] leading-4 text-muted"><Activity className="mt-0.5 h-3 w-3 shrink-0 text-neon-cyan" />Inventory lists Domain, Host, and generic Asset rows separately. Similar values across these tables may represent the same real-world asset; current data has no normalized identity or automatic deduplication.</p>
          </>
        )}
      </main>
    </AuthenticatedShell>
  );
}
