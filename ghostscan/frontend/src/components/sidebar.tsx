"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Boxes,
  Building2,
  FileText,
  FolderKanban,
  Ghost,
  LayoutDashboard,
  LogOut,
  Network,
  Settings,
  X,
} from "lucide-react";
import clsx from "clsx";
import { useAuthStore } from "@/lib/auth-store";

const navItems = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/assets", label: "Asset inventory", icon: Boxes },
  { href: "/graph", label: "Surface graph", icon: Network },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/organizations", label: "Organizations", icon: Building2 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar({ open = false, onClose }: { open?: boolean; onClose?: () => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuthStore();

  return (
    <>
      {open && <button type="button" aria-label="Close navigation" className="fixed inset-0 z-40 bg-black/55 backdrop-blur-sm md:hidden" onClick={onClose} />}
      <aside className={clsx(
        "fixed inset-y-0 left-0 z-50 flex h-screen w-[272px] shrink-0 flex-col border-r border-border bg-panel/95 px-3 transition-transform duration-200 md:sticky md:top-0 md:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full md:translate-x-0",
      )}>
        <div className="flex h-[76px] items-center gap-3 px-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-neon-cyan/25 bg-neon-cyan/10 text-neon-cyan">
            <Ghost className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold tracking-[0.14em] text-ink">GHOSTSCAN</div>
            <div className="mt-0.5 text-[10px] font-medium uppercase tracking-[0.18em] text-muted">Surface intelligence</div>
          </div>
          <button type="button" className="ml-auto rounded-md p-2 text-muted hover:bg-panel-alt md:hidden" onClick={onClose} aria-label="Close navigation"><X className="h-4 w-4" /></button>
        </div>

        <div className="px-3 pb-3 pt-1">
          <div className="rounded-lg border border-border bg-panel-alt/65 px-3 py-2.5">
            <div className="flex items-center gap-2 text-xs font-medium text-ink">
              <span className="h-1.5 w-1.5 rounded-full bg-risk-medium" />
              Recon is paused
            </div>
            <p className="mt-1 text-[11px] leading-4 text-muted">Scope validation is required before outbound scans can run.</p>
          </div>
        </div>

        <nav aria-label="Primary navigation" className="flex-1 space-y-1 px-1 py-3">
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-muted/80">Workspace</p>
          {navItems.map((item) => {
            const active = pathname === item.href || (item.href !== "/dashboard" && pathname?.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                onClick={onClose}
                className={clsx(
                  "group flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] font-medium transition-colors",
                  active
                    ? "bg-neon-green/10 text-neon-green ring-1 ring-inset ring-neon-green/15"
                    : "text-muted hover:bg-panel-alt hover:text-ink",
                )}
              >
                <item.icon className={clsx("h-[17px] w-[17px] shrink-0", active ? "text-neon-cyan" : "text-muted group-hover:text-ink")} aria-hidden="true" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-border px-2 py-4">
          <div className="flex items-center gap-3 rounded-lg px-2 py-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neon-green/10 text-xs font-semibold text-neon-green ring-1 ring-inset ring-neon-green/20">
              {user?.full_name?.[0]?.toUpperCase() || "?"}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-medium text-ink">{user?.full_name || "Analyst"}</div>
              <div className="mt-0.5 truncate text-[10px] uppercase tracking-[0.1em] text-muted">{user?.role || "viewer"}</div>
            </div>
            <button
              type="button"
              onClick={() => void logout().finally(() => router.push("/login"))}
              className="rounded-md p-2 text-muted transition hover:bg-risk-critical/10 hover:text-risk-critical"
              aria-label="Sign out"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
