"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Menu, Search } from "lucide-react";
import { useAuthStore } from "@/lib/auth-store";
import { Sidebar } from "@/components/sidebar";
import { CommandPalette } from "@/components/command-palette";
import { ThemeToggle } from "@/components/theme-toggle";

const routeLabels: Record<string, string> = {
  "/dashboard": "Overview",
  "/projects": "Projects",
  "/assets": "Asset inventory",
  "/graph": "Surface graph",
  "/reports": "Reports",
  "/organizations": "Organizations",
  "/settings": "Settings",
};

export function AuthenticatedShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() || "/dashboard";
  const { user, isLoading, fetchMe } = useAuthStore();
  const expireSession = useAuthStore((state) => state.expireSession);
  const [navOpen, setNavOpen] = useState(false);
  const label = routeLabels[pathname] || (pathname.startsWith("/projects/") ? "Project details" : "GhostScan");

  useEffect(() => {
    if (!user && isLoading) void fetchMe();
  }, [user, isLoading, fetchMe]);

  useEffect(() => {
    const handleSessionExpired = () => {
      expireSession();
      if (window.location.pathname !== "/login") router.replace("/login");
    };
    window.addEventListener("ghostscan:session-expired", handleSessionExpired);
    return () => window.removeEventListener("ghostscan:session-expired", handleSessionExpired);
  }, [expireSession, router]);

  useEffect(() => {
    if (!isLoading && !user) router.replace("/login");
  }, [isLoading, user, router]);

  useEffect(() => {
    setNavOpen(false);
  }, [pathname]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen bg-void">
        <div className="hidden w-[272px] border-r border-border bg-panel p-5 md:block">
          <div className="skeleton h-10 w-44" />
          <div className="mt-10 space-y-3">{Array.from({ length: 6 }).map((_, index) => <div key={index} className="skeleton h-9 w-full" />)}</div>
        </div>
        <main className="flex-1 p-6 md:p-9" aria-label="Loading workspace">
          <div className="skeleton h-7 w-48" />
          <div className="mt-3 skeleton h-4 w-80 max-w-full" />
          <div className="mt-8 grid grid-cols-2 gap-4 xl:grid-cols-4">{Array.from({ length: 4 }).map((_, index) => <div key={index} className="skeleton h-28" />)}</div>
          <div className="mt-6 skeleton h-72" />
        </main>
      </div>
    );
  }

  if (!user) return null;

  return (
    <div className="flex min-h-screen bg-void text-ink">
      <Sidebar open={navOpen} onClose={() => setNavOpen(false)} />
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 flex h-[62px] items-center justify-between border-b border-border bg-panel/80 px-4 backdrop-blur-xl sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setNavOpen(true)}
              className="rounded-lg border border-border bg-panel-alt p-2 text-muted hover:text-ink md:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="text-[11px] font-medium uppercase tracking-[0.17em] text-muted">GhostScan / Workspace</div>
              <h1 className="truncate text-sm font-semibold text-ink">{label}</h1>
            </div>
          </div>
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => window.dispatchEvent(new Event("ghostscan:open-command"))}
              className="hidden h-9 items-center gap-2 rounded-lg border border-border bg-panel-alt px-3 text-xs text-muted transition hover:border-neon-cyan/40 hover:text-ink sm:flex"
              aria-label="Search pages and projects"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Search workspace</span>
              <kbd className="ml-4 rounded border border-border bg-panel px-1.5 py-0.5 font-mono text-[10px] text-muted">⌘ K</kbd>
            </button>
            <ThemeToggle />
          </div>
        </header>
        {children}
      </div>
      <CommandPalette />
    </div>
  );
}
