import Image from "next/image";
import { Database, LogOut, RefreshCw } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import type { HealthResponse, UserProfile } from "@/types/cms";

interface NavbarProps {
  user: UserProfile | null;
  health: HealthResponse | null;
  onRefresh: () => void;
  onLogout: () => void;
}

export function Navbar({ user, health, onRefresh, onLogout }: NavbarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <Image src="/logo.svg" alt="LGPSM Logo" width={36} height={36} priority />
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold tracking-tight text-white">
                LGPSM Agentic CMS
              </span>
              <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-indigo-300">
                Phase 1
              </span>
            </div>
            <p className="text-xs text-slate-400">
              LangGraph Orchestrator &amp; MongoDB Atlas Control Plane
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-1.5 text-xs sm:flex">
            <Database className="h-3.5 w-3.5 text-slate-400" />
            <span className="text-slate-400">Atlas:</span>
            {health ? (
              <>
                <StatusBadge
                  value={health.database_connected ? "healthy" : "degraded"}
                  label={health.database_connected ? "Connected" : "Disconnected"}
                />
                {health.database_latency_ms !== null && (
                  <span className="text-slate-500">{health.database_latency_ms}ms</span>
                )}
              </>
            ) : (
              <span className="text-slate-500">Backend offline</span>
            )}
          </div>

          {user && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onRefresh}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
              <div className="hidden text-right md:block">
                <p className="text-xs font-medium text-slate-200">{user.full_name}</p>
                <p className="text-[11px] text-slate-400">{user.organization_id}</p>
              </div>
              <button
                type="button"
                onClick={onLogout}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:border-rose-500/40 hover:text-rose-300"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
