import type { Metadata } from "next";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "GhostScan — Recon Dashboard",
  description: "Reconnaissance dashboard for authorized security assessments.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-void text-neon-green/90 antialiased">
        <div className="scanline-overlay" />
        {children}
      </body>
    </html>
  );
}
