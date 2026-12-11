"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Plus, FolderKanban, ShieldCheck, ShieldOff } from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { api, getApiErrorMessage } from "@/lib/api";
import { Project } from "@/lib/types";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [authNote, setAuthNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function loadProjects() {
    api.get("/projects").then((res) => setProjects(res.data));
  }

  useEffect(() => {
    loadProjects();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.post("/projects", {
        name,
        description,
        authorization_confirmed: confirmed,
        authorization_note: authNote,
      });
      setShowForm(false);
      setName("");
      setDescription("");
      setAuthNote("");
      setConfirmed(false);
      loadProjects();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to create project");
    }
  }

  return (
    <AuthenticatedShell>
      <main className="p-8 max-w-6xl mx-auto">
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="font-mono text-2xl text-neon-green text-glow">Projects</h1>
            <p className="text-sm text-neon-green/50 font-mono mt-1">Authorized engagements &amp; lab scopes.</p>
          </div>
          <button
            onClick={() => setShowForm((s) => !s)}
            className="flex items-center gap-2 px-4 py-2 rounded-md bg-neon-green text-black font-mono text-sm font-semibold hover:shadow-glow transition"
          >
            <Plus className="w-4 h-4" />
            New Project
          </button>
        </div>

        {showForm && (
          <motion.form
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            onSubmit={handleCreate}
            className="glass rounded-xl p-6 mb-8 space-y-4"
          >
            <div>
              <label className="text-xs font-mono text-neon-green/60">PROJECT NAME</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green"
              />
            </div>
            <div>
              <label className="text-xs font-mono text-neon-green/60">DESCRIPTION</label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green"
                rows={2}
              />
            </div>
            <div>
              <label className="text-xs font-mono text-neon-green/60">AUTHORIZATION NOTE</label>
              <input
                value={authNote}
                onChange={(e) => setAuthNote(e.target.value)}
                placeholder="e.g. signed scope doc reference, or 'own lab environment'"
                className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green"
              />
            </div>
            <label className="flex items-center gap-2 text-sm font-mono text-neon-purple">
              <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
              I confirm I own or am explicitly authorized to assess this scope.
            </label>
            {error && <p className="text-xs text-risk-critical font-mono">{error}</p>}
            <button
              type="submit"
              className="px-4 py-2 rounded-md bg-neon-cyan/10 border border-neon-cyan text-neon-cyan font-mono text-sm hover:shadow-glow-cyan transition"
            >
              Create Project
            </button>
          </motion.form>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((p, i) => (
            <motion.div
              key={p.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
            >
              <Link
                href={`/projects/${p.id}`}
                className="block glass rounded-xl p-5 hover:shadow-glow transition h-full"
              >
                <div className="flex items-center justify-between mb-3">
                  <FolderKanban className="w-5 h-5 text-neon-cyan" />
                  {p.authorization_confirmed ? (
                    <ShieldCheck className="w-4 h-4 text-neon-green" />
                  ) : (
                    <ShieldOff className="w-4 h-4 text-risk-critical" />
                  )}
                </div>
                <h3 className="font-mono text-neon-green">{p.name}</h3>
                <p className="text-xs text-neon-green/50 mt-1 line-clamp-2">{p.description}</p>
                <span className="inline-block mt-3 text-[10px] font-mono uppercase tracking-widest px-2 py-1 rounded bg-black/40 text-neon-purple border border-neon-purple/30">
                  {p.status}
                </span>
              </Link>
            </motion.div>
          ))}
          {projects.length === 0 && (
            <p className="text-neon-green/40 font-mono text-sm col-span-full">
              No projects yet — create one to get started.
            </p>
          )}
        </div>
      </main>
    </AuthenticatedShell>
  );
}
