"use client";

import { useEffect, useState } from "react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { InvitationAcceptance, OrganizationInvitations } from "@/components/organization-invitations";
import { useAuthStore } from "@/lib/auth-store";
import { api } from "@/lib/api";

type Organization = { id: number; name: string };
type Member = { id: number; user_id: number; role: string };
type User = { id: number; email: string; is_active: boolean };

export default function OrganizationsPage() {
  const user = useAuthStore((s) => s.user);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [memberId, setMemberId] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [membersLoading, setMembersLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const orgs = await api.get("/organizations");
      setOrganizations(orgs.data);
      if (user?.role === "admin") {
        const result = await api.get("/users");
        setUsers(result.data.filter((u: User) => u.is_active));
      }
    } catch {
      setError("Could not load organizations. Check your connection or permissions.");
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => { if (user) void load(); }, [user]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (selected === null) { setMembers([]); return; }
    let cancelled = false;
    setMembers([]);
    setMembersLoading(true);
    api.get(`/organizations/${selected}/members`)
      .then((response) => { if (!cancelled) setMembers(response.data); })
      .catch(() => { if (!cancelled) setError("Could not load organization members."); })
      .finally(() => { if (!cancelled) setMembersLoading(false); });
    return () => { cancelled = true; };
  }, [selected]);

  async function create(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      await api.post("/organizations", { name });
      setName(""); await load(); setMessage("Organization created.");
    } catch (err: any) { setError(err?.response?.data?.detail || "Could not create organization."); }
    finally { setBusy(false); }
  }
  async function addMember(e: React.FormEvent) {
    e.preventDefault(); if (selected === null || !memberId) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await api.post(`/organizations/${selected}/members`, { user_id: Number(memberId) });
      const response = await api.get(`/organizations/${selected}/members`);
      setMembers(response.data); setMemberId(""); setMessage("Member added.");
    } catch (err: any) { setError(err?.response?.data?.detail || "Could not add member."); }
    finally { setBusy(false); }
  }

  async function removeMember(member: Member) {
    if (selected === null || !window.confirm(`Remove user #${member.user_id}? Project grants in this organization will also be removed.`)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await api.delete(`/organizations/${selected}/members/${member.id}`);
      const response = await api.get(`/organizations/${selected}/members`);
      setMembers(response.data); setMessage("Member and associated project grants removed.");
    } catch (err: any) { setError(typeof err?.response?.data?.detail === "string" ? err.response.data.detail : "Could not remove member."); }
    finally { setBusy(false); }
  }
  async function changeRole(member: Member) {
    if (selected === null) return;
    const role = member.role === "owner" ? "member" : "owner";
    if (!window.confirm(`Change user #${member.user_id} to organization ${role}?`)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await api.patch(`/organizations/${selected}/members/${member.id}/role`, { role });
      const response = await api.get(`/organizations/${selected}/members`);
      setMembers(response.data); setMessage("Organization role updated.");
    } catch (err: any) { setError(typeof err?.response?.data?.detail === "string" ? err.response.data.detail : "Could not update role."); }
    finally { setBusy(false); }
  }
  const canRemove = user?.role === "admin" || members.some((member) => member.user_id === user?.id && member.role === "owner");

  return <AuthenticatedShell><main className="p-8 max-w-4xl mx-auto space-y-6">
    <h1 className="font-mono text-2xl text-neon-green">Organization registry</h1>
    <p role="note" className="text-sm text-neon-cyan">Registry only: memberships do not grant project access or isolate project data. Do not use GhostScan for mutually untrusted tenants.</p>
    {error && <p role="alert" className="text-risk-critical">{error}</p>}
    {message && <p role="status" className="text-neon-green">{message}</p>}
    {user && <InvitationAcceptance userId={user.id} onAccepted={load} />}
    {user?.role === "admin" && <form onSubmit={create} className="glass rounded-xl p-5 flex flex-wrap gap-3">
      <label htmlFor="organization-name" className="text-neon-green">New organization</label>
      <input id="organization-name" value={name} onChange={(e) => setName(e.target.value)} required maxLength={255} className="bg-black/40 border border-border rounded px-3 text-neon-green" />
      <button disabled={busy || !name.trim()} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">Create</button>
    </form>}
    <section className="glass rounded-xl p-5 space-y-4">
      <h2 className="text-neon-green">Organizations</h2>
      {loading ? <p>Loading organizations…</p> : organizations.length === 0 ? <p>No organizations available.</p> :
        <ul className="space-y-2">{organizations.map((org) => <li key={org.id}>
          <button onClick={() => { setSelected(org.id); setError(""); setMessage(""); }} aria-pressed={selected === org.id} className="text-neon-cyan underline">{org.name}</button>
        </li>)}</ul>}
    </section>
    {selected !== null && <section className="glass rounded-xl p-5 space-y-4">
      <h2 className="text-neon-green">Members of {organizations.find((o) => o.id === selected)?.name}</h2>
      {membersLoading ? <p>Loading members…</p> : <ul className="space-y-2">{members.map((member) => <li key={member.id} className="flex flex-wrap items-center gap-3">
        <span>{users.find((u) => u.id === member.user_id)?.email || `User #${member.user_id}`} — {member.role}</span>
        {user?.role === "admin" && <button disabled={busy} onClick={() => void changeRole(member)} className="text-neon-cyan underline disabled:opacity-40">{member.role === "owner" ? "Demote to member" : "Make owner"}</button>}
        {canRemove && member.role === "member" && <button disabled={busy} onClick={() => void removeMember(member)} className="text-risk-critical underline disabled:opacity-40">Remove</button>}
      </li>)}</ul>}
      <p className="text-xs">Only platform administrators can add users or change owner roles. Transfer project ownership before removing a project owner.</p>
      {user?.role === "admin" && <form onSubmit={addMember} className="flex flex-wrap gap-3">
        <label htmlFor="new-member">Add existing user</label>
        <select id="new-member" required value={memberId} onChange={(e) => setMemberId(e.target.value)} className="bg-black border border-border rounded px-2 text-neon-green">
          <option value="">Select a user</option>{users.map((u) => <option key={u.id} value={u.id}>{u.email}</option>)}
        </select>
        <button disabled={busy || !memberId} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">Add member</button>
      </form>}
    </section>}
    {selected !== null && canRemove && <OrganizationInvitations key={selected} organizationId={selected} />}
  </main></AuthenticatedShell>;
}
