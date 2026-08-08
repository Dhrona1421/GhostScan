"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/lib/auth-store";
import { Sidebar } from "@/components/sidebar";
import { CommandPalette } from "@/components/command-palette";
import { Ghost } from "lucide-react";

export function AuthenticatedShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { user, isLoading, fetchMe } = useAuthStore();

  useEffect(() => {
    fetchMe();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!isLoading && !user) {
      router.push("/login");
    }
  }, [isLoading, user, router]);

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="flex flex-col items-center gap-4 text-neon-green">
          <Ghost className="w-10 h-10 animate-pulse-slow" />
          <span className="font-mono text-sm tracking-widest terminal-caret">LOADING</span>
        </div>
      </div>
    );
  }

  if (!user) return null;

  return (
    <div className="flex">
      <CommandPalette />
      <Sidebar />
      <div className="flex-1 min-w-0">{children}</div>
    </div>
  );
}
