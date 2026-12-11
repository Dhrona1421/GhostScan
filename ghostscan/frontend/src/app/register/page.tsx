"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import { Ghost, UserPlus } from "lucide-react";
import { useAuthStore } from "@/lib/auth-store";
import { getApiErrorMessage } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const register = useAuthStore((s) => s.register);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await register(email, fullName, password);
      router.push("/login");
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, "Registration failed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center px-6">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass w-full max-w-sm rounded-xl p-8"
      >
        <div className="flex items-center gap-2 justify-center mb-6 text-neon-green">
          <Ghost className="w-6 h-6" />
          <span className="font-mono tracking-widest">GHOSTSCAN</span>
        </div>
        <p className="text-xs text-neon-green/60 mb-4">New accounts have viewer access. An administrator must grant additional permissions.</p>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="text-xs text-neon-green/60 font-mono">FULL NAME</label>
            <input
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green focus:shadow-glow transition"
            />
          </div>
          <div>
            <label className="text-xs text-neon-green/60 font-mono">EMAIL</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green focus:shadow-glow transition"
            />
          </div>
          <div>
            <label className="text-xs text-neon-green/60 font-mono">PASSWORD</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green focus:outline-none focus:border-neon-green focus:shadow-glow transition"
            />
          </div>
          {error && <p className="text-xs text-risk-critical font-mono">{error}</p>}
          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 bg-neon-green text-black font-semibold py-2 rounded-md hover:shadow-glow transition disabled:opacity-50"
          >
            <UserPlus className="w-4 h-4" />
            {loading ? "Creating..." : "Create Account"}
          </button>
        </form>
        <p className="text-xs text-center text-neon-green/50 mt-6 font-mono">
          Already have an account?{" "}
          <Link href="/login" className="text-neon-cyan hover:text-glow">
            Sign In
          </Link>
        </p>
      </motion.div>
    </main>
  );
}
