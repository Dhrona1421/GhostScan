import type { Metadata } from "next";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "GhostScan — Attack Surface Intelligence",
  description: "An evidence-led inventory and monitoring workspace for assets you are authorized to assess.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark" data-scroll-behavior="smooth">
      <body className="min-h-screen bg-void text-ink antialiased">
        {children}
      </body>
    </html>
  );
}
