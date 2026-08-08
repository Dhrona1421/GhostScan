"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { FileText, Download, Plus } from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { api } from "@/lib/api";
import { Project } from "@/lib/types";

interface ReportRecord {
  id: number;
  title: string;
  format: "html" | "pdf" | "json" | "csv";
  created_at: string;
}

const FORMATS = ["html", "pdf", "json", "csv"] as const;

export default function ReportsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [title, setTitle] = useState("Assessment Report");
  const [format, setFormat] = useState<(typeof FORMATS)[number]>("html");
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    api.get("/projects").then((res) => {
      setProjects(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  function loadReports(id: number) {
    api.get(`/projects/${id}/reports`).then((res) => setReports(res.data));
  }

  useEffect(() => {
    if (selectedId) loadReports(selectedId);
  }, [selectedId]);

  async function generate() {
    if (!selectedId) return;
    setGenerating(true);
    try {
      await api.post(`/projects/${selectedId}/reports`, { title, format });
      loadReports(selectedId);
    } finally {
      setGenerating(false);
    }
  }

  function download(reportId: number) {
    if (!selectedId) return;
    window.open(
      `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1"}/projects/${selectedId}/reports/${reportId}/download`,
      "_blank"
    );
  }

  return (
    <AuthenticatedShell>
      <main className="p-8 max-w-4xl mx-auto space-y-8">
        <div>
          <h1 className="font-mono text-2xl text-neon-green text-glow">Reports</h1>
          <p className="text-sm text-neon-green/50 font-mono mt-1">
            Generate executive-ready exports of your recon findings.
          </p>
        </div>

        <div className="glass rounded-xl p-6 flex flex-col md:flex-row gap-3 md:items-end">
          <div>
            <label className="text-xs font-mono text-neon-green/60">PROJECT</label>
            <select
              value={selectedId ?? ""}
              onChange={(e) => setSelectedId(Number(e.target.value))}
              className="mt-1 bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green font-mono block"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1">
            <label className="text-xs font-mono text-neon-green/60">TITLE</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green font-mono"
            />
          </div>
          <div>
            <label className="text-xs font-mono text-neon-green/60">FORMAT</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as any)}
              className="mt-1 bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green font-mono block"
            >
              {FORMATS.map((f) => (
                <option key={f} value={f}>
                  {f.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={generate}
            disabled={generating || !selectedId}
            className="flex items-center gap-2 px-4 py-2 rounded-md bg-neon-green text-black font-mono text-sm font-semibold hover:shadow-glow transition disabled:opacity-50"
          >
            <Plus className="w-4 h-4" />
            {generating ? "Generating..." : "Generate"}
          </button>
        </div>

        <div className="space-y-2">
          {reports.map((r, i) => (
            <motion.div
              key={r.id}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
              className="glass rounded-lg p-4 flex items-center justify-between"
            >
              <div className="flex items-center gap-3">
                <FileText className="w-4 h-4 text-neon-cyan" />
                <div>
                  <div className="font-mono text-sm text-neon-green">{r.title}</div>
                  <div className="font-mono text-xs text-neon-green/40 uppercase">{r.format}</div>
                </div>
              </div>
              <button
                onClick={() => download(r.id)}
                className="flex items-center gap-1 text-xs font-mono text-neon-cyan hover:text-glow"
              >
                <Download className="w-3.5 h-3.5" />
                Download
              </button>
            </motion.div>
          ))}
          {reports.length === 0 && <p className="text-neon-green/30 font-mono text-sm">No reports generated yet.</p>}
        </div>
      </main>
    </AuthenticatedShell>
  );
}
