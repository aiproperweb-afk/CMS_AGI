"use client";

import { Code2, Server } from "lucide-react";

import type { RepositoryAnalysis } from "@/types/cms";

interface RepoFindingsPanelProps {
  repositories: RepositoryAnalysis[];
}

export function RepoFindingsPanel({ repositories }: RepoFindingsPanelProps) {
  if (repositories.length === 0) {
    return null;
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-white">Repository Understanding</h3>
        <p className="text-xs text-slate-400">
          Read-only evidence extracted from frontend and backend GitHub repositories
        </p>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        {repositories.map((repo) => (
          <div
            key={repo.repo_analysis_id}
            className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-white">
                {repo.role === "frontend" ? (
                  <Code2 className="h-4 w-4 text-indigo-400" />
                ) : (
                  <Server className="h-4 w-4 text-emerald-400" />
                )}
                <span className="capitalize">{repo.role} Repository</span>
              </div>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                {repo.files_inspected_count} files inspected
              </span>
            </div>

            <p className="mt-1 truncate font-mono text-[11px] text-slate-400">
              {repo.repository_url}
            </p>

            <dl className="mt-3 grid grid-cols-2 gap-2 text-[11px]">
              <div>
                <dt className="text-slate-500">Language</dt>
                <dd className="text-slate-200">{repo.language || "Unknown"}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Framework</dt>
                <dd className="text-slate-200">
                  {repo.framework || "Unknown"} {repo.framework_version || ""}
                </dd>
              </div>
              {repo.routing_architecture && (
                <div>
                  <dt className="text-slate-500">Routing</dt>
                  <dd className="text-slate-200">{repo.routing_architecture}</dd>
                </div>
              )}
              {repo.styling_system && (
                <div>
                  <dt className="text-slate-500">Styling</dt>
                  <dd className="text-slate-200">{repo.styling_system}</dd>
                </div>
              )}
              {repo.database_technology && (
                <div>
                  <dt className="text-slate-500">Database</dt>
                  <dd className="text-slate-200">{repo.database_technology}</dd>
                </div>
              )}
              <div>
                <dt className="text-slate-500">Discovered Artifacts</dt>
                <dd className="text-slate-200">
                  {repo.role === "frontend"
                    ? `${repo.reusable_components.length} component(s)`
                    : `${repo.discovered_endpoints.length} endpoint(s), ${repo.data_models.length} model(s)`}
                </dd>
              </div>
            </dl>
          </div>
        ))}
      </div>
    </section>
  );
}
