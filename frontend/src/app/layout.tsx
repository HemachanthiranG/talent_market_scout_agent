import type { Metadata } from "next";
import "@/styles/globals.css";
export const metadata: Metadata = { title: "Talent Market Scout", description: "Evidence-backed hiring market research" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body><header className="nav"><a href="/">Talent Market Scout</a><nav><a href="/dashboard">Dashboard</a><a href="/new-scout">New research</a></nav></header><main>{children}</main></body></html>; }
