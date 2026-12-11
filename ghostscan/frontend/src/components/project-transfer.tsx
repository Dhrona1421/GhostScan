"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Project } from "@/lib/types";

type User = { id: number; email: string; is_active: boolean; role: string };
type Member = { user_id: number };

export function ProjectTransfer({ project, onTransferred }: { project: Project; onTransferred: (project: Project) => void }) {
  const [candidates, setCandidates] = useState<User[]>([]);
  const [target, setTarget] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (project.organization_id === null) return;
    let cancelled = false;
    setLoading(true); setError(""); setTarget("");
    Promise.all([api.get("/users"), api.get(`/organizations/${project.organization_id}/members`)])
      .then(([users, members]) => {
        if (cancelled) return;
        const ids = new Set<number>(members.data.map((member: Member) => member.user_id));
        setCandidates(users.data.filter((u: User) => u.is_active && u.id !== project.owner_id && ids.has(u.id) && (u.role === "analyst" || u.role === "admin")));
      }).catch(() => { if (!cancelled) setError("Could not load eligible owners."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [project.id, project.organization_id, project.owner_id]);

  async function transfer(e: React.FormEvent) {
    e.preventDefault();
    const candidate = candidates.find((u) => u.id === Number(target));
    if (!candidate || !window.confirm(`Transfer ownership to ${candidate.email}? The old owner loses implicit project access. Platform admins retain global access.`)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await api.post(`/projects/${project.id}/transfer-owner`, { new_owner_id: candidate.id, expected_owner_id: project.owner_id });
      onTransferred(result.data); setMessage("Ownership transferred.");
    } catch (err: any) { setError(typeof err?.response?.data?.detail === "string" ? err.response.data.detail : "Could not transfer ownership."); }
    finally { setBusy(false); }
  }

  return <section className="glass rounded-xl p-6 space-y-3 text-sm font-mono">
    <h2 className="text-neon-green">Transfer project ownership</h2>
    <p>Only active analysts or admins in this organization are eligible. Any explicit grants for the old and new owners are removed; the new owner receives implicit access.</p>
    {error && <p role="alert" className="text-risk-critical">{error}</p>}
    {message && <p role="status" className="text-neon-green">{message}</p>}
    {loading ? <p>Loading eligible owners…</p> : candidates.length === 0 ? <p>No other eligible organization members.</p> :
      <form onSubmit={transfer} className="flex flex-wrap gap-3 items-center">
        <label htmlFor="transfer-target">New owner</label>
        <select id="transfer-target" required value={target} onChange={(e) => setTarget(e.target.value)} className="bg-black border border-border rounded px-2 text-neon-green">
          <option value="">Select user</option>{candidates.map((u) => <option key={u.id} value={u.id}>{u.email}</option>)}
        </select>
        <button disabled={busy || !target} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">{busy ? "Transferring…" : "Transfer"}</button>
      </form>}
  </section>;
}
