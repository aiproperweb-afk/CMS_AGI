"use client";

import { useState } from "react";
import { FolderGit2, Globe, Plus } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { formatTimestamp, INPUT_MODE_LABELS } from "@/lib/formatters";
import { projectService } from "@/services/project-service";
import type { ProjectRecord } from "@/types/cms";

interface ProjectListProps {
  projects: ProjectRecord[];
  onProjectCreated: (project: ProjectRecord) => void;
  onSelectThread: (threadId: string) => void;
  onError: (msg: string) => void;
}

export function ProjectList({
  projects,
  onProjectCreated,
  onSelectThread,
  onError,
}: ProjectListProps) {
  const [showQuickCreate, setShowQuickCreate] = useState(false);
  const [name, setName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [creating, setCreating] = useState(false);

  async function handleQuickCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreating(true);
    try {
      const created = await projectService.createProject({
        name,
        website_url: websiteUrl.trim() || undefined,
      });
      setName("");
      setWebsiteUrl("");
      setShowQuickCreate(false);
      onProjectCreated(created);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setCreating(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-white">Organization Projects</h2>
          <p className="text-xs text-slate-400">
            Scoped strictly to your tenant organization ({projects.length})
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowQuickCreate((prev) => !prev)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
        >
          <Plus className="h-3.5 w-3.5" />
          New Project
        </button>
      </div>

      {showQuickCreate && (
        <form
          onSubmit={handleQuickCreate}
          className="mb-4 space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/70 p-3"
        >
          <input
            type="text"
            required
            minLength={2}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Project name"
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
          />
          <input
            type="url"
            value={websiteUrl}
            onChange={(e) => setWebsiteUrl(e.target.value)}
            placeholder="Optional website URL (https://...)"
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowQuickCreate(false)}
              className="rounded-md px-2.5 py-1 text-xs text-slate-400 hover:text-slate-200"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating}
              className="rounded-md bg-brand-600 px-3 py-1 text-xs font-medium text-white hover:bg-brand-500 disabled:opacity-50"
            >
              {creating ? "Creating..." : "Create"}
            </button>
          </div>
        </form>
      )}

      {projects.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
          No projects yet. Submit a website or repository in the Workflow Launcher to initialize one.
        </div>
      ) : (
        <div className="space-y-2.5">
          {projects.map((project) => (
            <div
              key={project.project_id}
              className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-3.5 transition hover:border-slate-700"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-medium text-white">{project.name}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                    {project.project_id}
                  </p>
                </div>
                <StatusBadge value={project.status} />
              </div>

              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                {project.input_mode && (
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                    {INPUT_MODE_LABELS[project.input_mode]}
                  </span>
                )}
                {project.website_url && (
                  <span className="inline-flex items-center gap-1">
                    <Globe className="h-3 w-3 text-slate-500" />
                    {project.website_url}
                  </span>
                )}
                {project.frontend_repository_url && (
                  <span className="inline-flex items-center gap-1">
                    <FolderGit2 className="h-3 w-3 text-slate-500" />
                    {project.frontend_repository_url}
                  </span>
                )}
              </div>

              <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-500">
                <span>Updated {formatTimestamp(project.updated_at)}</span>
                {project.latest_thread_id && (
                  <button
                    type="button"
                    onClick={() => onSelectThread(project.latest_thread_id!)}
                    className="font-medium text-indigo-400 hover:text-indigo-300"
                  >
                    Inspect Thread →
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
