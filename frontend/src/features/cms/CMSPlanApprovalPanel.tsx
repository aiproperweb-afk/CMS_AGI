"use client";

import { useState } from "react";
import { Check, FileCode2, MessageSquareWarning, Sparkles, X } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { cmsService } from "@/services/cms-service";
import type { CMSPlan } from "@/types/cms";

interface CMSPlanApprovalPanelProps {
  projectId: string | null;
  hasSiteModel: boolean;
  plan: CMSPlan | null;
  onPlanUpdated: (plan: CMSPlan) => void;
  onError: (msg: string) => void;
}

export function CMSPlanApprovalPanel({
  projectId,
  hasSiteModel,
  plan,
  onPlanUpdated,
  onError,
}: CMSPlanApprovalPanelProps) {
  const [busy, setBusy] = useState(false);
  const [comment, setComment] = useState("");

  if (!projectId) return null;

  async function handleGeneratePlan() {
    if (!projectId) return;
    setBusy(true);
    try {
      const created = await cmsService.generatePlan(projectId);
      onPlanUpdated(created);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to generate CMSPlan");
    } finally {
      setBusy(false);
    }
  }

  async function handleDecision(decision: "approve" | "reject" | "request_modifications") {
    if (!plan) return;
    setBusy(true);
    try {
      const res = await cmsService.submitPlanApproval(plan.cms_plan_id, {
        decision,
        plan_version: plan.plan_version,
        plan_hash: plan.plan_hash,
        comment: comment.trim() || undefined,
      });
      setComment("");
      onPlanUpdated(res.plan);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to submit CMSPlan decision");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-white">
              Phase 3 · Website-Specific CMSPlan &amp; Human Approval Gate
            </h2>
            {plan && <StatusBadge value={plan.status} />}
          </div>
          <p className="text-xs text-slate-400">
            Derived strictly from persisted SiteModel. Explicit human approval bound to plan hash is required before code generation.
          </p>
        </div>

        {hasSiteModel && (!plan || plan.status === "rejected" || plan.status === "failed") && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleGeneratePlan()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-brand-500 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {busy ? "Generating CMSPlan..." : "Generate CMSPlan from SiteModel"}
          </button>
        )}
      </div>

      {!plan ? (
        <div className="mt-4 rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
          {hasSiteModel
            ? "SiteModel is ready. Click 'Generate CMSPlan from SiteModel' to design the website-specific CMS."
            : "Complete Phase 2 analysis first so a SiteModel is available for CMS planning."}
        </div>
      ) : (
        <div className="mt-4 space-y-4 text-xs">
          <div className="grid gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 sm:grid-cols-4">
            <div>
              <span className="text-slate-500">Plan Version</span>
              <p className="font-mono font-semibold text-white">v{plan.plan_version}</p>
            </div>
            <div>
              <span className="text-slate-500">Plan Hash</span>
              <p className="truncate font-mono text-indigo-300" title={plan.plan_hash}>
                {plan.plan_hash.slice(0, 16)}...
              </p>
            </div>
            <div>
              <span className="text-slate-500">Scenario</span>
              <p className="text-slate-200">{plan.repository_change_plan.scenario}</p>
            </div>
            <div>
              <span className="text-slate-500">Validation</span>
              <p className={plan.validation_report?.passed ? "text-emerald-300" : "text-rose-300"}>
                {plan.validation_report?.passed
                  ? `Passed (repairs: ${plan.validation_report.repair_iterations})`
                  : "Failed"}
              </p>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
              <h3 className="mb-2 font-semibold text-white">
                Pages &amp; Templates ({plan.pages.length})
              </h3>
              <ul className="space-y-1.5 text-slate-300">
                {plan.pages.map((p) => (
                  <li key={p.route} className="flex items-center justify-between">
                    <span className="font-mono text-[11px]">{p.route}</span>
                    <span className="text-slate-400">
                      {p.template_name} · {p.editable_sections_count} editable / {p.locked_sections_count} locked
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
              <h3 className="mb-2 font-semibold text-white">
                Puck Components ({plan.components.length})
              </h3>
              <ul className="space-y-1.5 text-slate-300">
                {plan.components.map((c) => (
                  <li key={c.component_id} className="flex items-center justify-between">
                    <span className="font-medium text-indigo-300">{c.puck_component_type}</span>
                    <span className="text-slate-400">
                      Editable: {c.editable_fields.join(", ") || "none"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
              <h3 className="mb-2 font-semibold text-white">
                Derived Content Collections ({plan.content_models.length})
              </h3>
              {plan.content_models.length === 0 ? (
                <p className="text-slate-500">No repeated dynamic collections needed for this site.</p>
              ) : (
                <ul className="space-y-1.5 text-slate-300">
                  {plan.content_models.map((col) => (
                    <li key={col.collection_name}>
                      <span className="font-mono text-emerald-300">{col.collection_name}</span>:{" "}
                      {col.fields.map((f) => f.name).join(", ")}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
              <h3 className="mb-2 flex items-center gap-1.5 font-semibold text-white">
                <FileCode2 className="h-3.5 w-3.5 text-indigo-400" />
                MongoDB, APIs, Media &amp; Repo Plan
              </h3>
              <p className="text-slate-300">
                MongoDB Collections: {plan.mongodb_architecture.collections.map((c) => c.collection_name).join(", ")}
              </p>
              <p className="mt-1 text-slate-400">
                APIs: {plan.api_architecture.length} · Roles: {plan.auth_and_permissions.roles.map((r) => r.role).join(", ")}
              </p>
              <p className="mt-1 text-slate-400">
                Media ({plan.media_architecture.provider}): {plan.media_architecture.upload_mode}
              </p>
              <p className="mt-1 text-slate-400">
                Files planned: {plan.repository_change_plan.files.map((f) => f.path).join(", ")}
              </p>
            </div>
          </div>

          {plan.risks_and_assumptions.length > 0 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-amber-200">
              <p className="font-semibold">Risks &amp; Unresolved Assumptions</p>
              <ul className="mt-1 list-disc pl-5">
                {plan.risks_and_assumptions.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}

          {plan.status === "awaiting_approval" && (
            <div className="space-y-3 rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-4">
              <input
                type="text"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Optional approval comment or modification request..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
              />
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleDecision("approve")}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  Approve Plan &amp; Generate CMS
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleDecision("request_modifications")}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs font-medium text-amber-300 hover:bg-amber-500/20 disabled:opacity-50"
                >
                  <MessageSquareWarning className="h-3.5 w-3.5" />
                  Request Modifications
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleDecision("reject")}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                >
                  <X className="h-3.5 w-3.5" />
                  Reject Plan
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
