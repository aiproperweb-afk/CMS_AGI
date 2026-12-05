import type { Metadata } from "next";

import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "LGPSM · Agentic CMS Generator",
  description:
    "Phase 1 Foundation: Stateful LangGraph orchestration and MongoDB Atlas CMS control plane.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-950 text-slate-100">{children}</body>
    </html>
  );
}
