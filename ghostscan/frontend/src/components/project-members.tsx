"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Member = { id: number; user_id: number; role: "viewer" | "editor" };
type User = { id: number; email: string; is_active: boolean; role: string };

export function ProjectMembers({ projectId, organizationId, isAdmin }: { projectId: number; organizationId: number | null; isAdmin: boolean }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [selected, setSelected] = useState("");
  const [role, setRole] = useState<"viewer" | "editor">("viewer");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function load() {
    setLoading(true); setError("");
    try {
      const response = await api.get(`/projects/${projectId}/members`);
      setMembers(response.data);
      if (isAdmin) {
        const allUsers = await api.get("/users");
        setUsers(allUsers.data.filter((u: User) => u.is_active));
      }
    } catch { setError("Could not load project members."); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [projectId, isAdmin]); // eslint-disable-line react-hooks/exhaustive-deps

  async function add(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      await api.post(`/projects/${projectId}/members`, { user_id: Number(selected), role });
      setSelected(""); await load(); setMessage("Project member added.");
    } catch (err: any) { setError(typeof err?.response?.data?.detail === "string" ? err.response.data.detail : "Could not add member."); }
    finally { setBusy(false); }
  }
  async function remove(member: Member) {
    if (!window.confirm(`Remove project access for user #${member.user_id}?`)) return;
    setBusy(true); setError(""); setMessage("");
    try { await api.delete(`/projects/${projectId}/members/${member.id}`); await load(); setMessage("Project access removed."); }
    catch (err: any) { setError(typeof err?.response?.data?.detail === "string" ? err.response.data.detail : "Could not remove member."); }
    finally { setBusy(false); }
  }

  return <section className="glass rounded-xl p-6 space-y-3 text-sm font-mono">
    <h2 className="text-neon-green">Project members</h2>
    <p>Viewers can read; editors can edit inventory and notes. Project settings, deletion and report generation remain owner/admin only. All members must remain organization members.</p>
    {error && <p role="alert" className="text-risk-critical">{error}</p>}
    {message && <p role="status" className="text-neon-green">{message}</p>}
    {loading ? <p>Loading members…</p> : members.length === 0 ? <p>No shared members. The project owner is not shown here.</p> :
      <ul className="space-y-2">{members.map((member) => <li key={member.id} className="flex gap-3 items-center">
        <span>{users.find((u) => u.id === member.user_id)?.email || `User #${member.user_id}`} — {member.role}</span>
        {isAdmin && <button onClick={() => void remove(member)} disabled={busy} className="text-risk-critical underline disabled:opacity-40">Remove</button>}
      </li>)}</ul>}
    {isAdmin && organizationId !== null && <form onSubmit={add} className="flex flex-wrap gap-3 items-center">
      <label htmlFor="project-member-user">Add existing organization member</label>
      <select id="project-member-user" required value={selected} onChange={(e) => setSelected(e.target.value)} className="bg-black border border-border rounded px-2 text-neon-green">
        <option value="">Select user</option>{users.map((u) => <option key={u.id} value={u.id}>{u.email}</option>)}
      </select>
      <label htmlFor="project-member-role">Permission</label>
      <select id="project-member-role" value={role} onChange={(e) => setRole(e.target.value as "viewer" | "editor")} className="bg-black border border-border rounded px-2 text-neon-green"><option value="viewer">Viewer</option><option value="editor">Editor</option></select>
      <button disabled={busy || !selected} className="px-3 py-2 bg-neon-green text-black rounded disabled:opacity-40">Add</button>
    </form>}
    {isAdmin && organizationId === null && <p>Assign an organization before sharing this project.</p>}
  </section>;
}
