import type { ApprovalStatus, InputMode, WorkflowStatus } from "@/types/cms";

export const INPUT_MODE_LABELS: Record<InputMode, string> = {
  MODE_A_SITEMAP_URL: "Mode A · Sitemap URL",
  MODE_B_WEBSITE_URL: "Mode B · Live Website URL",
  MODE_C_FRONTEND_REPO: "Mode C · GitHub Frontend Repo",
  MODE_D_FRONTEND_AND_BACKEND_REPOS: "Mode D · Frontend + Backend Repos",
  MODE_E_WEBSITE_AND_REPOS: "Mode E · Website + Source Repos",
};

export function formatTimestamp(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function classifyClientInputs(inputs: {
  sitemap_url?: string;
  website_url?: string;
  frontend_repository_url?: string;
  backend_repository_url?: string;
}): InputMode | null {
  const hasSitemap = Boolean(inputs.sitemap_url?.trim());
  const hasWebsite = Boolean(inputs.website_url?.trim());
  const hasFrontend = Boolean(inputs.frontend_repository_url?.trim());
  const hasBackend = Boolean(inputs.backend_repository_url?.trim());

  if (!hasSitemap && !hasWebsite && !hasFrontend && !hasBackend) return null;
  if (hasBackend && !hasFrontend) return null;
  if ((hasWebsite || hasSitemap) && (hasFrontend || hasBackend)) {
    return "MODE_E_WEBSITE_AND_REPOS";
  }
  if (hasFrontend && hasBackend) return "MODE_D_FRONTEND_AND_BACKEND_REPOS";
  if (hasFrontend) return "MODE_C_FRONTEND_REPO";
  if (hasSitemap && !hasWebsite) return "MODE_A_SITEMAP_URL";
  if (hasWebsite) return "MODE_B_WEBSITE_URL";
  return null;
}

export function statusColorClass(status: WorkflowStatus | ApprovalStatus | string): string {
  switch (status) {
    case "completed":
    case "approved":
    case "healthy":
      return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
    case "awaiting_approval":
    case "pending":
    case "paused":
    case "changes_requested":
      return "border-amber-500/30 bg-amber-500/10 text-amber-300";
    case "running":
    case "initializing":
      return "border-indigo-500/30 bg-indigo-500/10 text-indigo-300";
    case "failed":
    case "rejected":
    case "cancelled":
    case "degraded":
      return "border-rose-500/30 bg-rose-500/10 text-rose-300";
    default:
      return "border-slate-700 bg-slate-800 text-slate-300";
  }
}
