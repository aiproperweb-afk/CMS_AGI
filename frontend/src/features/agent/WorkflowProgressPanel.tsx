"use client";

import { useState } from "react";
import { Activity, CheckCircle2, Clock, PauseCircle, Play } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { formatTimestamp, INPUT_MODE_LABELS } from "@/lib/formatters";
import { agentService } from "@/services/agent-service";
import type { AgentThread, WorkflowArtifacts } from "@/types/cms";

interface WorkflowProgressPanelProps {
  threads: AgentThread[];
  selectedThread: AgentThread | null;
  artifacts: WorkflowArtifacts | null;
  onSelectThread: (threadId: string) => void;
  onResumed: (thread: AgentThread) => void;
  onError: (msg: string) => void;
}

export function WorkflowProgressPanel({
  threads,
  selectedThread,
  artifacts,
  onSelectThread,
  onResumed,
  onError,
}: WorkflowProgressPanelProps) {
  const [resuming, setResuming] = useState(false);

  async function handleResume() {
    if (!selectedThread) return;
    setResuming(true);
    try {
      const updated = await agentService.resumeThread(selectedThread.thread_id, {
        action: "continue",
        comment: "Resumed from dashboard",
      });
      onResumed(updated);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to resume workflow");
    } finally {
      setResuming(false);
    }
  }

  const canResume =
    selectedThread &&
    (selectedThread.workflow_status === "paused" ||
      selectedThread.workflow_status === "awaiting_approval");

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">Agent Execution &amp; Checkpoints</h2>
          <p className="text-xs text-slate-400">
            LangGraph stateful execution trace backed by MongoDBSaver
          </p>
        </div>

        {threads.length > 0 && (
          <select
            value={selectedThread?.thread_id || ""}
            onChange={(e) => onSelectThread(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-slate-200 focus:border-brand-500 focus:outline-none"
          >
            {threads.map((t) => (
              <option key={t.thread_id} value={t.thread_id}>
                {t.thread_id} · {t.workflow_status}
              </option>
            ))}
          </select>
        )}
      </div>

      {!selectedThread ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-500">
          No active agent threads. Launch a workflow to inspect node execution and checkpoints.
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Workflow Status</p>
              <div className="mt-1">
                <StatusBadge value={selectedThread.workflow_status} />
              </div>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Current Step</p>
              <p className="mt-1 font-mono text-xs text-white">{selectedThread.current_step}</p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Classified Mode</p>
              <p className="mt-1 text-xs text-indigo-300">
                {selectedThread.input_type
                  ? INPUT_MODE_LABELS[selectedThread.input_type]
                  : "Classifying..."}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Checkpoints</p>
              <p className="mt-1 text-xs text-slate-200">
                {artifacts ? `${artifacts.checkpoints_count} persisted` : "—"}
              </p>
            </div>
          </div>

          {selectedThread.pending_question && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              <div className="flex items-start gap-2">
                <PauseCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="font-semibold">Human-in-the-Loop Interrupt Active</p>
                  <p className="opacity-90">{selectedThread.pending_question}</p>
                </div>
              </div>
              {canResume && (
                <button
                  type="button"
                  onClick={handleResume}
                  disabled={resuming}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {resuming ? "Resuming..." : "Resume Thread"}
                </button>
              )}
            </div>
          )}

          {selectedThread.errors.length > 0 && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              <p className="font-semibold">Execution Errors</p>
              <ul className="mt-1 list-disc pl-4">
                {selectedThread.errors.map((err, idx) => (
                  <li key={idx}>{err}</li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <Activity className="h-3.5 w-3.5" />
              Node Execution History
            </h3>
            <div className="space-y-2">
              {selectedThread.step_history.map((item, idx) => (
                <div
                  key={`${item.step}-${idx}`}
                  className="flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/50 px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2.5">
                    {item.status === "completed" ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    ) : (
                      <Clock className="h-3.5 w-3.5 text-amber-400" />
                    )}
                    <span className="font-mono text-slate-200">{item.step}</span>
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusBadge value={item.status} />
                    <span className="text-[11px] text-slate-500">
                      {formatTimestamp(item.timestamp)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {artifacts && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="mb-1.5 text-xs font-semibold text-slate-300">
                Phase 1 Analysis Readiness Manifest
              </p>
              <pre className="max-h-48 overflow-auto font-mono text-[11px] text-slate-400">
                {JSON.stringify(artifacts.analysis_manifest, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
