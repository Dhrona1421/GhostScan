"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { LayoutDashboard, FolderKanban, Network, FileText, Settings, Search, Boxes } from "lucide-react";

const actions = [
  { label: "Go to Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Go to Projects", href: "/projects", icon: FolderKanban },
  { label: "Go to Asset inventory", href: "/assets", icon: Boxes },
  { label: "Go to Visualization", href: "/graph", icon: Network },
  { label: "Go to Reports", href: "/reports", icon: FileText },
  { label: "Go to Settings", href: "/settings", icon: Settings },
];

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const router = useRouter();

  useEffect(() => {
    function handler(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
      if (e.key === "Escape") setOpen(false);
    }
    const openFromToolbar = () => setOpen(true);
    document.addEventListener("keydown", handler);
    window.addEventListener("ghostscan:open-command", openFromToolbar);
    return () => {
      document.removeEventListener("keydown", handler);
      window.removeEventListener("ghostscan:open-command", openFromToolbar);
    };
  }, []);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[1000] flex items-start justify-center bg-black/55 px-4 pt-[12vh] backdrop-blur-sm"
      onClick={() => setOpen(false)}
    >
      <div role="dialog" aria-modal="true" aria-label="Command menu" onClick={(e) => e.stopPropagation()} className="w-full max-w-lg">
        <Command className="glass rounded-xl overflow-hidden border border-neon-green/30 shadow-glow">
          <div className="flex items-center gap-2 px-4 py-3 border-b border-border">
            <Search className="w-4 h-4 text-neon-green/50" />
            <Command.Input
              autoFocus
              placeholder="Type a command or search..."
              className="bg-transparent flex-1 outline-none text-sm font-mono text-neon-green placeholder:text-neon-green/30"
            />
            <kbd className="text-[10px] text-neon-green/40 font-mono border border-border rounded px-1.5 py-0.5">ESC</kbd>
          </div>
          <Command.List className="max-h-80 overflow-y-auto p-2">
            <Command.Empty className="text-center text-sm text-neon-green/40 font-mono py-6">
              No results found.
            </Command.Empty>
            {actions.map((a) => (
              <Command.Item
                key={a.href}
                onSelect={() => {
                  router.push(a.href);
                  setOpen(false);
                }}
                className="flex items-center gap-3 px-3 py-2 rounded-md text-sm font-mono text-neon-green/80 cursor-pointer aria-selected:bg-neon-green/10 aria-selected:text-neon-green"
              >
                <a.icon className="w-4 h-4" />
                {a.label}
              </Command.Item>
            ))}
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
