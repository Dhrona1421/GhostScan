"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Invitation = { id: number; recipient_user_id: number; expires_at: string; accepted_at: string | null; revoked_at: string | null };

function expirationTimestamp(value: string) {
  const normalized = value.endsWith("Z") || /[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`;
  const timestamp = Date.parse(normalized);
  return Number.isNaN(timestamp) ? null : timestamp;
}

function expirationLabel(value: string) {
  const timestamp = expirationTimestamp(value);
  return timestamp === null ? "date unavailable" : new Date(timestamp).toLocaleString();
}

export function InvitationAcceptance({ userId, onAccepted }: { userId: number; onAccepted: () => Promise<void> }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  async function accept(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      await api.post("/organization-invitations/accept", { code: code.trim() });
      setCode(""); await onAccepted(); setMessage("Invitation accepted. Organization membership does not automatically grant project access.");
    } catch { setError("Invitation unavailable. Check the code, account, expiry, or ask the sender."); }
    finally { setBusy(false); }
  }
  return <section className="glass rounded-xl p-5 space-y-3 text-sm">
    <h2 className="text-neon-green">Accept an invitation</h2>
    <p>Your account ID is <strong>{userId}</strong>. Share it with the organization owner through a trusted channel. Invitations are bound to this account.</p>
    <form onSubmit={accept} className="flex flex-wrap gap-3 items-center">
      <label htmlFor="invite-code">Invitation code</label>
      <input id="invite-code" type="password" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" spellCheck={false} required className="bg-black/40 border border-border rounded px-3 py-2 text-neon-green" />
      <button disabled={busy || !code.trim()} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">Accept</button>
    </form>
    {error && <p role="alert" className="text-risk-critical">{error}</p>}
    {message && <p role="status" className="text-neon-green">{message}</p>}
  </section>;
}

export function OrganizationInvitations({ organizationId }: { organizationId: number }) {
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [recipient, setRecipient] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [now, setNow] = useState(0);
  async function load(isActive: () => boolean = () => true) {
    if (isActive()) setLoading(true);
    try {
      const result = await api.get<Invitation[]>(`/organizations/${organizationId}/invitations`);
      if (isActive()) setInvitations(result.data);
    } catch { if (isActive()) setError("Could not load invitations."); }
    finally { if (isActive()) setLoading(false); }
  }
  useEffect(() => {
    let active = true;
    void load(() => active);
    return () => { active = false; };
  }, [organizationId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const updateNow = () => setNow(Date.now());
    updateNow();
    const interval = window.setInterval(updateNow, 60_000);
    return () => window.clearInterval(interval);
  }, []);
  async function create(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setMessage(""); setCode("");
    try {
      const response = await api.post(`/organizations/${organizationId}/invitations`, { recipient_user_id: Number(recipient), expires_hours: 24 });
      setCode(response.data.code); setRecipient(""); await load();
    } catch { setError("Could not create the invitation. Check your permissions and the account ID."); }
    finally { setBusy(false); }
  }
  async function revoke(id: number) {
    if (!window.confirm("Revoke this unused invitation?")) return;
    setBusy(true); setError(""); setMessage("");
    try { await api.post(`/organizations/${organizationId}/invitations/${id}/revoke`); await load(); setMessage("Invitation revoked."); }
    catch { setError("Could not revoke this invitation. It may already be used or revoked."); }
    finally { setBusy(false); }
  }
  function status(item: Invitation) {
    if (item.accepted_at) return "accepted";
    if (item.revoked_at) return "revoked";
    const expiration = expirationTimestamp(item.expires_at);
    if (expiration === null) return "unknown";
    return expiration <= now ? "expired" : "pending";
  }
  return <section className="glass rounded-xl p-5 space-y-3 text-sm">
    <h2 className="text-neon-green">Account-bound invitations</h2>
    <p>Confirm the recipient&apos;s account ID out of band. Codes expire after 24 hours, grant only ordinary organization membership, and are shown once. Deliver the code through a trusted channel.</p>
    {error && <p role="alert" className="text-risk-critical">{error}</p>}
    {message && <p role="status" className="text-neon-green">{message}</p>}
    {code && <div role="status" className="space-y-2"><label htmlFor="issued-code">Copy this code now; it cannot be retrieved again. Dismiss it before creating another.</label><input id="issued-code" readOnly value={code} onFocus={(e) => e.currentTarget.select()} className="w-full bg-black/40 border border-border rounded px-3 py-2 text-neon-green" /><button type="button" onClick={() => setCode("")} className="underline text-neon-cyan">Dismiss code</button></div>}
    <form onSubmit={create} className="flex flex-wrap gap-3 items-center">
      <label htmlFor="invite-recipient">Recipient account ID</label>
      <input id="invite-recipient" type="number" min="1" step="1" required value={recipient} onChange={(e) => setRecipient(e.target.value)} className="bg-black/40 border border-border rounded px-3 py-2 text-neon-green" />
      <button disabled={busy || !recipient || !!code} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">Create invitation</button>
    </form>
    {loading ? <p>Loading invitations…</p> : invitations.length === 0 ? <p>No invitations.</p> : <ul className="space-y-2">{invitations.map((item) => <li key={item.id} className="flex flex-wrap gap-3 items-center">
      <span>Account #{item.recipient_user_id} — {status(item)} — expires {expirationLabel(item.expires_at)}</span>
      {status(item) === "pending" && <button disabled={busy} onClick={() => void revoke(item.id)} className="underline text-risk-critical disabled:opacity-40">Revoke</button>}
    </li>)}</ul>}
    {invitations.length === 100 && <p>Showing the most recent 100 invitations.</p>}
  </section>;
}
