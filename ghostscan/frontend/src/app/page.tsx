"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { Ghost, ShieldCheck, Network, FileText, Terminal } from "lucide-react";

const features = [
  {
    icon: Network,
    title: "Asset Discovery",
    desc: "Organize domains, subdomains, IPs, and technologies for scopes you're authorized to assess.",
  },
  {
    icon: ShieldCheck,
    title: "Authorized-Only Workflow",
    desc: "Every project requires an explicit authorization confirmation before any scan can run.",
  },
  {
    icon: Terminal,
    title: "Passive Recon Jobs",
    desc: "Background DNS, TLS, and HTTP fingerprinting jobs with live progress tracking.",
  },
  {
    icon: FileText,
    title: "Professional Reporting",
    desc: "Export polished HTML, PDF, JSON, and CSV reports for stakeholders.",
  },
];

export default function LandingPage() {
  return (
    <main className="relative overflow-hidden">
      <nav className="flex items-center justify-between px-8 py-6 max-w-7xl mx-auto">
        <div className="flex items-center gap-2 text-neon-green">
          <Ghost className="w-6 h-6" />
          <span className="font-mono text-lg tracking-widest">GHOSTSCAN</span>
        </div>
        <div className="flex items-center gap-4">
          <Link href="/login" className="text-sm text-neon-cyan hover:text-glow transition">
            Login
          </Link>
          <Link
            href="/register"
            className="text-sm px-4 py-2 rounded-md bg-neon-green/10 border border-neon-green text-neon-green hover:shadow-glow transition"
          >
            Get Started
          </Link>
        </div>
      </nav>

      <section className="max-w-5xl mx-auto text-center pt-24 pb-32 px-6">
        <motion.h1
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
          className="font-mono text-5xl md:text-6xl font-bold tracking-tight text-glow"
        >
          Reconnaissance,{" "}
          <span className="text-neon-cyan">organized</span>.
        </motion.h1>
        <motion.p
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.15 }}
          className="mt-6 text-lg text-neon-green/70 max-w-2xl mx-auto font-mono"
        >
          A dashboard for discovering, organizing, and visualizing assets in scopes
          you own or are explicitly authorized to assess.
          <span className="terminal-caret" />
        </motion.p>
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.3 }}
          className="mt-10 flex items-center justify-center gap-4"
        >
          <Link
            href="/register"
            className="px-6 py-3 rounded-md bg-neon-green text-black font-semibold hover:shadow-glow transition"
          >
            Launch Console
          </Link>
          <Link
            href="/login"
            className="px-6 py-3 rounded-md border border-neon-cyan text-neon-cyan hover:shadow-glow-cyan transition"
          >
            Sign In
          </Link>
        </motion.div>
      </section>

      <section className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 px-6 pb-24">
        {features.map((f, i) => (
          <motion.div
            key={f.title}
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5, delay: i * 0.1 }}
            className="glass rounded-xl p-6 hover:shadow-glow transition"
          >
            <f.icon className="w-8 h-8 text-neon-cyan mb-4" />
            <h3 className="font-mono text-lg text-neon-green mb-2">{f.title}</h3>
            <p className="text-sm text-neon-green/60 leading-relaxed">{f.desc}</p>
          </motion.div>
        ))}
      </section>

      <footer className="text-center text-xs text-neon-green/40 pb-10 font-mono">
        For authorized security assessments and lab environments only. No exploit execution. No credential attacks.
      </footer>
    </main>
  );
}
