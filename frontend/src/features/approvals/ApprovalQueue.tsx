"use client";

import { useState } from "react";
import { Check, MessageSquareWarning, X } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { formatTimestamp } from "@/lib/formatters";
import { agentService } from "@/services/agent-service";
import type { ApprovalRecord } from "@/types/cms";

interface ApprovalQueueProps {
  approvals: ApprovalRecord[];
  onDecisionSubmitted: (record: ApprovalRecord) => void;
  onError: (msg: string) => void;
}

export function ApprovalQueue({
  approvals,
  onDecisionSubmitted,
  onError,
}: ApprovalQueueProps) {
  const [comments, setComments] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  async function submitDecision(
    approval: ApprovalRecord,
    decision: "approve" | "reject" | "request_changes"
  ) {
    setBusyId(approval.approval_id);
    try {
      const updated = await agentService.submitApproval(approval.thread_id, {
        decision,
        comment: comments[approval.approval_id]?.trim() || undefined,
      });
      onDecisionSubmitted(updated);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to submit approval decision");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-4">
        <h2 className="text-base font-semibold text-white">Human-in-the-Loop Approvals</h2>
        <p className="text-xs text-slate-400">
          Authorize, request changes, or reject paused LangGraph execution gates
        </p>
      </div>

      {approvals.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
          No approval requests recorded yet.
        </div>
      ) : (
        <div className="space-y-3">
          {approvals.map((item) => {
            const actionable =
              item.status === "pending" || item.status === "changes_requested";
            return (
              <div
                key={item.approval_id}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium text-white">{item.title}</p>
                    <p className="mt-0.5 text-xs text-slate-400">{item.description}</p>
                    <p className="mt-1 font-mono text-[11px] text-slate-500">
                      Thread: {item.thread_id} · {formatTimestamp(item.created_at)}
                    </p>
                  </div>
                  <StatusBadge value={item.status} />
                </div>

                {item.decision_comment && (
                  <p className="mt-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-300">
                    Review note: {item.decision_comment}
                  </p>
                )}

                {actionable && (
                  <div className="mt-3 space-y-2.5 border-t border-slate-800/80 pt-3">
                    <input
                      type="text"
                      value={comments[item.approval_id] || ""}
                      onChange={(e) =>
                        setComments((prev) => ({
                          ...prev,
                          [item.approval_id]: e.target.value,
                        }))
                      }
                      placeholder="Optional reviewer comment..."
                      className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
                    />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={busyId === item.approval_id}
                        onClick={() => submitDecision(item, "approve")}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve &amp; Complete
                      </button>
                      <button
                        type="button"
                        disabled={busyId === item.approval_id}
                        onClick={() => submitDecision(item, "request_changes")}
                        className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 transition hover:bg-amber-500/20 disabled:opacity-50"
                      >
                        <MessageSquareWarning className="h-3.5 w-3.5" />
                        Request Changes
                      </button>
                      <button
                        type="button"
                        disabled={busyId === item.approval_id}
                        onClick={() => submitDecision(item, "reject")}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-50"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
