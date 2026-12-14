"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { User, Save } from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { useAuthStore } from "@/lib/auth-store";
import { api, getApiErrorMessage } from "@/lib/api";

export default function SettingsPage() {
  const { user, fetchMe } = useAuthStore();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (user?.full_name) setFullName(user.full_name);
  }, [user?.full_name]);

  async function handleSave() {
    setSaving(true);
    setSaved(false);
    setError("");
    try {
      await api.patch("/users/me", { full_name: fullName });
      await fetchMe();
      setSaved(true);
    } catch (cause: unknown) {
      setError(getApiErrorMessage(cause, "Could not save your profile. Please try again."));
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
          {error && <p role="alert" className="rounded-md border border-risk-critical/25 bg-risk-critical/5 px-3 py-2 text-sm text-risk-critical">{error}</p>}
          {saved && <p role="status" className="rounded-md border border-neon-green/20 bg-neon-green/5 px-3 py-2 text-sm text-neon-green">Profile saved.</p>}
          <div className="flex items-center gap-2 text-neon-cyan mb-2">
            <User className="w-4 h-4" />
            <h2 className="font-mono text-sm uppercase tracking-widest">Profile</h2>
          </div>
          <div>
            <label htmlFor="profile-email" className="text-xs font-mono text-neon-green/60">EMAIL</label>
            <input
              id="profile-email"
              disabled
              value={user?.email || ""}
              className="mt-1 w-full bg-black/20 border border-border rounded-md px-3 py-2 text-sm text-neon-green/50 font-mono"
            />
          </div>
          <div>
            <label htmlFor="profile-full-name" className="text-xs font-mono text-neon-green/60">FULL NAME</label>
            <input
              id="profile-full-name"
              autoComplete="name"
              maxLength={255}
              value={fullName}
              onChange={(e) => { setFullName(e.target.value); setSaved(false); setError(""); }}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green font-mono focus:outline-none focus:border-neon-green"
            />
          </div>
          <div>
            <label htmlFor="profile-role" className="text-xs font-mono text-neon-green/60">ROLE</label>
            <input
              id="profile-role"
              disabled
              value={user?.role || ""}
              className="mt-1 w-full bg-black/20 border border-border rounded-md px-3 py-2 text-sm text-neon-green/50 font-mono uppercase"
            />
          </div>
          <button
            type="button"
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
