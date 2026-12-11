"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Ghost,
  LayoutDashboard,
  FolderKanban,
  Building2,
  Network,
  FileText,
  Settings,
  Bell,
  LogOut,
} from "lucide-react";
import clsx from "clsx";
import { useAuthStore } from "@/lib/auth-store";

const navItems = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/organizations", label: "Organizations", icon: Building2 },
  { href: "/graph", label: "Visualization", icon: Network },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuthStore();

  return (
    <aside className="hidden md:flex flex-col w-60 shrink-0 border-r border-border bg-panel/80 backdrop-blur-xl h-screen sticky top-0">
      <div className="flex items-center gap-2 px-6 py-6 text-neon-green">
        <Ghost className="w-6 h-6" />
        <span className="font-mono tracking-widest text-sm">GHOSTSCAN</span>
      </div>

      <nav className="flex-1 px-3 space-y-1">
        {navItems.map((item) => {
          const active = pathname?.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={clsx(
                "flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-mono transition",
                active
                  ? "bg-neon-green/10 text-neon-green border border-neon-green/30 shadow-glow"
                  : "text-neon-green/50 hover:text-neon-green hover:bg-neon-green/5"
              )}
            >
              <item.icon className="w-4 h-4" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="px-3 pb-6 space-y-1 border-t border-border pt-4">
        <button className="w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm font-mono text-neon-cyan/70 hover:text-neon-cyan hover:bg-neon-cyan/5 transition">
          <Bell className="w-4 h-4" />
          Notifications
        </button>
        <div className="flex items-center gap-3 px-3 py-2 text-xs text-neon-green/50 font-mono">
          <div className="w-7 h-7 rounded-full bg-neon-green/10 border border-neon-green/30 flex items-center justify-center text-neon-green">
            {user?.full_name?.[0]?.toUpperCase() || "?"}
          </div>
          <div className="flex-1 truncate">
            <div className="text-neon-green truncate">{user?.full_name}</div>
            <div className="text-neon-green/40 truncate">{user?.role}</div>
          </div>
        </div>
        <button
          onClick={() => {
            logout();
            router.push("/login");
          }}
          className="w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm font-mono text-neon-pink/70 hover:text-neon-pink hover:bg-neon-pink/5 transition"
        >
          <LogOut className="w-4 h-4" />
          Sign Out
        </button>
      </div>
    </aside>
  );
}
