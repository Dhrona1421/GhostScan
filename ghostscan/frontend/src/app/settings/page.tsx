"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { User, Save } from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { useAuthStore } from "@/lib/auth-store";
import { api } from "@/lib/api";

export default function SettingsPage() {
  const { user, fetchMe } = useAuthStore();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  async function handleSave() {
    setSaving(true);
    setSaved(false);
    try {
      await api.patch("/users/me", { full_name: fullName });
      await fetchMe();
      setSaved(true);
    } finally {
      setSaving(false);
    }
  }

  return (
    <AuthenticatedShell>
      <main className="p-8 max-w-2xl mx-auto space-y-8">
        <div>
          <h1 className="font-mono text-2xl text-neon-green text-glow">Settings</h1>
          <p className="text-sm text-neon-green/50 font-mono mt-1">Manage your profile.</p>
        </div>

        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="glass rounded-xl p-6 space-y-4">
          <div className="flex items-center gap-2 text-neon-cyan mb-2">
            <User className="w-4 h-4" />
            <h2 className="font-mono text-sm uppercase tracking-widest">Profile</h2>
          </div>
          <div>
            <label className="text-xs font-mono text-neon-green/60">EMAIL</label>
            <input
              disabled
              value={user?.email || ""}
              className="mt-1 w-full bg-black/20 border border-border rounded-md px-3 py-2 text-sm text-neon-green/50 font-mono"
            />
          </div>
          <div>
            <label className="text-xs font-mono text-neon-green/60">FULL NAME</label>
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green font-mono focus:outline-none focus:border-neon-green"
            />
          </div>
          <div>
            <label className="text-xs font-mono text-neon-green/60">ROLE</label>
            <input
              disabled
              value={user?.role || ""}
              className="mt-1 w-full bg-black/20 border border-border rounded-md px-3 py-2 text-sm text-neon-green/50 font-mono uppercase"
            />
          </div>
          <button
            onClick={handleSave}
            disabled={saving}
            className="flex items-center gap-2 px-4 py-2 rounded-md bg-neon-green text-black font-mono text-sm font-semibold hover:shadow-glow transition disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {saving ? "Saving..." : saved ? "Saved" : "Save Changes"}
          </button>
        </motion.div>
      </main>
    </AuthenticatedShell>
  );
}
