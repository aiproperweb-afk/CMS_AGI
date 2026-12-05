"use client";

import { useMemo, useState } from "react";
import { Play, Sparkles } from "lucide-react";

import { classifyClientInputs, INPUT_MODE_LABELS } from "@/lib/formatters";
import { agentService } from "@/services/agent-service";
import type { ProjectRecord, WorkflowGenerateResponse } from "@/types/cms";

interface WorkflowInputFormProps {
  projects: ProjectRecord[];
  onWorkflowStarted: (res: WorkflowGenerateResponse) => void;
  onError: (msg: string) => void;
}

export function WorkflowInputForm({
  projects,
  onWorkflowStarted,
  onError,
}: WorkflowInputFormProps) {
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [projectName, setProjectName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [sitemapUrl, setSitemapUrl] = useState("");
  const [frontendRepoUrl, setFrontendRepoUrl] = useState("");
  const [backendRepoUrl, setBackendRepoUrl] = useState("");
  const [githubAccessRef, setGithubAccessRef] = useState("");
  const [requireApproval, setRequireApproval] = useState(true);
  const [useHostingerCdn, setUseHostingerCdn] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const detectedMode = useMemo(
    () =>
      classifyClientInputs({
        website_url: websiteUrl,
        sitemap_url: sitemapUrl,
        frontend_repository_url: frontendRepoUrl,
        backend_repository_url: backendRepoUrl,
      }),
    [websiteUrl, sitemapUrl, frontendRepoUrl, backendRepoUrl]
  );

  const backendMissingFrontend = Boolean(
    backendRepoUrl.trim() && !frontendRepoUrl.trim()
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (backendMissingFrontend) {
      onError("Backend repository URL requires a frontend repository URL.");
      return;
    }
    setSubmitting(true);
    try {
      const response = await agentService.generateWorkflow({
        project_id: selectedProjectId || undefined,
        project_name: projectName.trim(),
        website_url: websiteUrl.trim() || undefined,
        sitemap_url: sitemapUrl.trim() || undefined,
        frontend_repository_url: frontendRepoUrl.trim() || undefined,
        backend_repository_url: backendRepoUrl.trim() || undefined,
        github_access_reference: githubAccessRef.trim() || undefined,
        deployment_preferences: {
          target_platform: "hostinger",
          use_hostinger_cdn: useHostingerCdn,
        },
        require_approval: requireApproval,
      });
      setGithubAccessRef("");
      onWorkflowStarted(response);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to initialize LangGraph workflow");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-white">Initialize Agentic CMS Workflow</h2>
          <p className="text-xs text-slate-400">
            Supports Modes A–E with SSRF validation, GitHub access checks, and MongoDB checkpointing
          </p>
        </div>
        {detectedMode && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            <Sparkles className="h-3.5 w-3.5" />
            {INPUT_MODE_LABELS[detectedMode]}
          </span>
        )}
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Project Name *</label>
            <input
              type="text"
              required
              minLength={2}
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              placeholder="Acme Corporate CMS"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              Attach to Existing Project (Optional)
            </label>
            <select
              value={selectedProjectId}
              onChange={(e) => {
                const pid = e.target.value;
                setSelectedProjectId(pid);
                const found = projects.find((p) => p.project_id === pid);
                if (found && !projectName) {
                  setProjectName(found.name);
                }
              }}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-brand-500 focus:outline-none"
            >
              <option value="">Create new project automatically</option>
              {projects.map((proj) => (
                <option key={proj.project_id} value={proj.project_id}>
                  {proj.name} ({proj.project_id})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              Live Website URL (Mode B / E)
            </label>
            <input
              type="url"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              placeholder="https://example.com"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              Sitemap URL (Mode A / E)
            </label>
            <input
              type="url"
              value={sitemapUrl}
              onChange={(e) => setSitemapUrl(e.target.value)}
              placeholder="https://example.com/sitemap.xml"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              GitHub Frontend Repo (Mode C / D / E)
            </label>
            <input
              type="url"
              value={frontendRepoUrl}
              onChange={(e) => setFrontendRepoUrl(e.target.value)}
              placeholder="https://github.com/org/frontend-app"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">
              GitHub Backend Repo (Mode D / E)
            </label>
            <input
              type="url"
              value={backendRepoUrl}
              onChange={(e) => setBackendRepoUrl(e.target.value)}
              placeholder="https://github.com/org/backend-api"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">
            GitHub Access Reference (Encrypted at rest, never sent to LLM)
          </label>
          <input
            type="password"
            value={githubAccessRef}
            onChange={(e) => setGithubAccessRef(e.target.value)}
            placeholder="Optional installation reference or fine-grained token"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs">
          <label className="inline-flex cursor-pointer items-center gap-2 text-slate-300">
            <input
              type="checkbox"
              checked={requireApproval}
              onChange={(e) => setRequireApproval(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900 text-brand-500"
            />
            Pause for Human-in-the-Loop approval gate
          </label>
          <label className="inline-flex cursor-pointer items-center gap-2 text-slate-300">
            <input
              type="checkbox"
              checked={useHostingerCdn}
              onChange={(e) => setUseHostingerCdn(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900 text-brand-500"
            />
            Prepare Hostinger CDN media config
          </label>
        </div>

        {backendMissingFrontend && (
          <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
            Providing a backend GitHub repository also requires a frontend GitHub repository URL.
          </p>
        )}

        <button
          type="submit"
          disabled={submitting || !detectedMode || backendMissingFrontend}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-brand-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Play className="h-4 w-4" />
          {submitting ? "Executing LangGraph Workflow..." : "Start LangGraph Workflow"}
        </button>
      </form>
    </section>
  );
}
