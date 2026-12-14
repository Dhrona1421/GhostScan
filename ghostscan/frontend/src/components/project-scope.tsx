"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { api, getApiErrorMessage } from "@/lib/api";
import { ProjectScope } from "@/lib/types";

interface ProjectScopeManagerProps {
  projectId: number;
  canManage: boolean;
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function ProjectScopeManager({ projectId, canManage }: ProjectScopeManagerProps) {
  const [scopes, setScopes] = useState<ProjectScope[]>([]);
  const [hostname, setHostname] = useState("");
  const [authorizationReference, setAuthorizationReference] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [revokingId, setRevokingId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [message, setMessage] = useState("");

  const loadScopes = useCallback(async () => {
    setLoading(true);
    setError("");
    setLoadError("");
    try {
      const response = await api.get(`/projects/${projectId}/scope`, { params: { limit: 100 } });
      setScopes(response.data);
    } catch (cause: unknown) {
      setLoadError(getApiErrorMessage(cause, "Could not load this project's scope records."));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void loadScopes();
  }, [loadScopes]);

  async function addScope(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await api.post(`/projects/${projectId}/scope`, {
        hostname,
        authorization_reference: authorizationReference,
        expires_at: new Date(expiresAt).toISOString(),
        confirm_authorized: confirmed,
      });
      setScopes((current) => [response.data, ...current]);
      setHostname("");
      setAuthorizationReference("");
      setExpiresAt("");
      setConfirmed(false);
      await loadScopes();
      setMessage("Exact-host scope recorded as an operator attestation. Scan submissions remain disabled pending independent security review.");
    } catch (cause: unknown) {
      setError(getApiErrorMessage(cause, "Could not record this scope. Check authorization, project access, hostname, and expiry."));
    } finally {
      setBusy(false);
    }
  }

  async function revokeScope(scope: ProjectScope) {
    if (!window.confirm(`Revoke project scope for ${scope.hostname}? This action is audited.`)) return;
    setRevokingId(scope.id);
    setError("");
    setMessage("");
    try {
      const response = await api.post(`/projects/${projectId}/scope/${scope.id}/revoke`, {
        reason: "Revoked by an authorized project operator.",
      });
      setScopes((current) => current.map((entry) => entry.id === scope.id ? response.data : entry));
      setMessage(`Scope for ${scope.hostname} was revoked.`);
    } catch (cause: unknown) {
      setError(getApiErrorMessage(cause, "Could not revoke this scope. Check project access and retry."));
    } finally {
      setRevokingId(null);
    }
  }

  return (
    <section className="glass rounded-xl p-6 space-y-5" aria-labelledby="project-scope-title">
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-1 h-5 w-5 shrink-0 text-neon-cyan" aria-hidden="true" />
        <div className="space-y-1">
          <h2 id="project-scope-title" className="font-mono text-sm uppercase tracking-widest text-neon-green">
            Authorized hostname scope
          </h2>
          <p className="text-sm text-neon-cyan/80">
            Exact hostnames only. Authorization references and operator attestations are recorded, not independently verified.
            This allowlist does not enable network activity.
          </p>
        </div>
      </div>

      {error && <p role="alert" className="rounded-lg border border-risk-critical/25 bg-risk-critical/5 px-3 py-2 text-sm text-risk-critical">{error}</p>}
      {loadError && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-risk-critical/25 bg-risk-critical/5 px-3 py-2 text-sm text-risk-critical">
          <span>{loadError}</span>
          <button type="button" onClick={() => void loadScopes()} className="font-semibold underline">Retry</button>
        </div>
      )}
      {message && <p role="status" className="rounded-lg border border-neon-green/20 bg-neon-green/5 px-3 py-2 text-sm text-neon-green">{message}</p>}

      {canManage && (
        <form onSubmit={addScope} className="grid grid-cols-1 gap-4 rounded-lg border border-border bg-black/20 p-4 md:grid-cols-2">
          <div>
            <label htmlFor="scope-hostname" className="text-xs font-mono text-neon-green/70">EXACT HOSTNAME</label>
            <input
              id="scope-hostname"
              type="text"
              autoComplete="off"
              required
              maxLength={253}
              value={hostname}
              onChange={(event) => setHostname(event.target.value)}
              placeholder="app.example.com"
              className="mt-1 w-full rounded-md border border-border bg-black/40 px-3 py-2 text-sm text-neon-green focus:border-neon-green focus:outline-none"
            />
            <p className="mt-1 text-xs text-neon-cyan/60">No URL, IP literal, port, wildcard, or implicit subdomain coverage.</p>
          </div>
          <div>
            <label htmlFor="scope-expiry" className="text-xs font-mono text-neon-green/70">AUTHORIZATION EXPIRY</label>
            <input
              id="scope-expiry"
              type="datetime-local"
              required
              value={expiresAt}
              onChange={(event) => setExpiresAt(event.target.value)}
              className="mt-1 w-full rounded-md border border-border bg-black/40 px-3 py-2 text-sm text-neon-green focus:border-neon-green focus:outline-none"
            />
          </div>
          <div className="md:col-span-2">
            <label htmlFor="scope-reference" className="text-xs font-mono text-neon-green/70">AUTHORIZATION REFERENCE</label>
            <input
              id="scope-reference"
              type="text"
              required
              maxLength={512}
              value={authorizationReference}
              onChange={(event) => setAuthorizationReference(event.target.value)}
              placeholder="Contract, scope document, ticket, or engagement reference"
              className="mt-1 w-full rounded-md border border-border bg-black/40 px-3 py-2 text-sm text-neon-green focus:border-neon-green focus:outline-none"
            />
          </div>
          <label className="flex items-start gap-2 text-xs leading-5 text-neon-cyan md:col-span-2">
            <input
              type="checkbox"
              required
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
              className="mt-1 accent-emerald-400"
            />
            <span>I confirm this exact hostname is covered by current written authorization through the expiry shown above.</span>
          </label>
          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={busy || !confirmed}
              className="inline-flex items-center gap-2 rounded-md bg-neon-green px-4 py-2 text-sm font-semibold text-black transition hover:shadow-glow disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {busy ? "Recording scope…" : "Record authorized hostname"}
            </button>
          </div>
        </form>
      )}

      <div className="space-y-3">
        <h3 className="font-mono text-xs uppercase tracking-widest text-neon-green/70">Recorded scope</h3>
        {loading ? (
          <p role="status" className="text-sm text-neon-cyan/60">Loading project scope…</p>
        ) : loadError ? null : scopes.length === 0 ? (
          <p className="rounded-lg border border-border px-4 py-5 text-sm text-neon-cyan/60">No hostname scope has been recorded for this project.</p>
        ) : (
          <ul className="space-y-2">
            {scopes.map((scope) => {
              const state = scope.revoked_at ? "Revoked" : scope.is_active ? "Active scope record" : "Expired";
              return (
                <li key={scope.id} className="flex flex-col gap-3 rounded-lg border border-border bg-black/20 p-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1 text-sm">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="break-all font-mono text-neon-green">{scope.hostname}</span>
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-mono uppercase ${state === "Active scope record" ? "border-neon-green/30 text-neon-green" : "border-border text-neon-cyan/60"}`}>
                        {state}
                      </span>
                    </div>
                    <p className="break-words text-xs text-neon-cyan/70">Reference: {scope.authorization_reference}</p>
                    <p className="text-xs text-neon-cyan/60">Expires {formatDate(scope.expires_at)} · Recorded {formatDate(scope.created_at)}</p>
                    {scope.revoked_at && <p className="text-xs text-risk-critical/80">Revoked {formatDate(scope.revoked_at)}{scope.revocation_reason ? ` · ${scope.revocation_reason}` : ""}</p>}
                  </div>
                  {canManage && !scope.revoked_at && (
                    <button
                      type="button"
                      onClick={() => void revokeScope(scope)}
                      disabled={revokingId === scope.id}
                      className="inline-flex shrink-0 items-center justify-center gap-2 rounded border border-risk-critical/30 px-3 py-2 text-xs text-risk-critical hover:bg-risk-critical/10 disabled:opacity-40"
                    >
                      {revokingId === scope.id ? <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" /> : <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
                      {revokingId === scope.id ? "Revoking…" : "Revoke"}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div role="note" className="rounded-lg border border-risk-critical/20 bg-risk-critical/5 px-4 py-3 text-xs text-risk-critical/90">
        New scan submissions and worker execution are disabled pending independent security review. The downstream worker code is limited to bounded exact-host DNS/TLS/HTTP metadata and checks live scope, cancellation and deadlines, but its synthetic tests are not production verification. Limits are process-local, there is no egress firewall, and this registry is not proof of authorization or permission to assess a host.
      </div>
    </section>
  );
}
