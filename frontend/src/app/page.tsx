"use client";

import { useState } from "react";
import { Layers, Shield, Workflow } from "lucide-react";

import { AuthPanel } from "@/components/AuthPanel";
import { Navbar } from "@/components/Navbar";
import { NotificationBanner, type NotificationState } from "@/components/NotificationBanner";
import { WorkflowInputForm } from "@/features/agent/WorkflowInputForm";
import { WorkflowProgressPanel } from "@/features/agent/WorkflowProgressPanel";
import { AnalysisOverviewCard } from "@/features/analysis/AnalysisOverviewCard";
import { DiscoveredPagesTable } from "@/features/analysis/DiscoveredPagesTable";
import { RepoFindingsPanel } from "@/features/analysis/RepoFindingsPanel";
import { SiteModelSummaryModal } from "@/features/analysis/SiteModelSummaryModal";
import { ApprovalQueue } from "@/features/approvals/ApprovalQueue";
import { CMSPlanApprovalPanel } from "@/features/cms/CMSPlanApprovalPanel";
import { CMSWorkspace } from "@/features/cms/CMSWorkspace";
import { ProjectList } from "@/features/projects/ProjectList";
import { useAnalysisData } from "@/hooks/use-analysis-data";
import { useAuth } from "@/hooks/use-auth";
import { useWorkspaceData } from "@/hooks/use-workspace-data";
import { cmsService } from "@/services/cms-service";
import type { CMSPlan } from "@/types/cms";
import { useEffect } from "react";

export default function DashboardPage() {
  const { user, health, loading, login, register, logout, refreshHealth } = useAuth();
  const {
    projects,
    threads,
    approvals,
    selectedThread,
    selectedArtifacts,
    refreshAll,
    selectThread,
  } = useWorkspaceData(Boolean(user));
  const {
    analysis,
    routes,
    pages,
    repositories,
    siteModel,
    loading: analysisLoading,
    reloadAnalysis,
  } = useAnalysisData(selectedThread?.thread_id, selectedThread?.analysis_id);

  const [notification, setNotification] = useState<NotificationState | null>(null);
  const [siteModelOpen, setSiteModelOpen] = useState<boolean>(false);
  const [cmsPlan, setCmsPlan] = useState<CMSPlan | null>(null);

  const activeProjectId = selectedThread?.project_id || projects[0]?.project_id || null;

  useEffect(() => {
    if (!user || !activeProjectId) {
      setCmsPlan(null);
      return;
    }
    void cmsService.getLatestPlan(activeProjectId).then(setCmsPlan);
  }, [user, activeProjectId]);

  function showError(message: string) {
    setNotification({ type: "error", title: "Action Failed", message });
  }

  return (
    <div className="min-h-screen bg-slate-950">
      <Navbar
        user={user}
        health={health}
        onRefresh={() => {
          void refreshHealth();
          void refreshAll();
        }}
        onLogout={logout}
      />

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        <NotificationBanner
          notification={notification}
          onDismiss={() => setNotification(null)}
        />

        {loading ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-10 text-center text-sm text-slate-400">
            Initializing workspace session...
          </div>
        ) : !user ? (
          <div className="space-y-8">
            <div className="grid gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <Workflow className="mb-2 h-5 w-5 text-indigo-400" />
                <h2 className="text-sm font-semibold text-white">LangGraph State Machine</h2>
                <p className="mt-1 text-xs text-slate-400">
                  Deterministic Mode A–E routing, checkpoint persistence, and HITL pause/resume.
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <Layers className="mb-2 h-5 w-5 text-emerald-400" />
                <h2 className="text-sm font-semibold text-white">MongoDB Atlas Native</h2>
                <p className="mt-1 text-xs text-slate-400">
                  Async PyMongo persistence and official LangGraph MongoDBSaver checkpoints.
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <Shield className="mb-2 h-5 w-5 text-amber-400" />
                <h2 className="text-sm font-semibold text-white">Zero-Trust Boundaries</h2>
                <p className="mt-1 text-xs text-slate-400">
                  SSRF validation, organization isolation, encrypted repo refs, and audit logging.
                </p>
              </div>
            </div>

            <AuthPanel
              onLogin={async (email, password) => {
                await login(email, password);
                setNotification({
                  type: "success",
                  title: "Signed In",
                  message: "Authenticated workspace session established.",
                });
              }}
              onRegister={async (payload) => {
                await register(payload);
                setNotification({
                  type: "success",
                  title: "Workspace Created",
                  message: "Organization provisioned and authenticated.",
                });
              }}
              onError={showError}
            />
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-7">
              <WorkflowInputForm
                projects={projects}
                onWorkflowStarted={(res) => {
                  setNotification({
                    type: "success",
                    title: "Workflow Initialized",
                    message: `Thread ${res.thread_id} classified as ${res.input_type} (${res.workflow_status}).`,
                  });
                  void refreshAll(res.thread_id);
                }}
                onError={showError}
              />

              <WorkflowProgressPanel
                threads={threads}
                selectedThread={selectedThread}
                artifacts={selectedArtifacts}
                onSelectThread={(tid) => void selectThread(tid)}
                onResumed={(thread) => {
                  setNotification({
                    type: "success",
                    title: "Workflow Resumed",
                    message: `Thread ${thread.thread_id} transitioned to ${thread.workflow_status}.`,
                  });
                  void refreshAll(thread.thread_id);
                }}
                onError={showError}
              />
            </div>

            <div className="space-y-6 lg:col-span-5">
              <ApprovalQueue
                approvals={approvals}
                onDecisionSubmitted={(record) => {
                  setNotification({
                    type: "info",
                    title: "Approval Updated",
                    message: `Approval ${record.approval_id} marked as ${record.status}.`,
                  });
                  void refreshAll(record.thread_id);
                }}
                onError={showError}
              />

              <ProjectList
                projects={projects}
                onProjectCreated={(proj) => {
                  setNotification({
                    type: "success",
                    title: "Project Created",
                    message: `Created project ${proj.name} (${proj.project_id}).`,
                  });
                  void refreshAll();
                }}
                onSelectThread={(tid) => void selectThread(tid)}
                onError={showError}
              />
            </div>

            <div className="space-y-6 lg:col-span-12">
              <AnalysisOverviewCard
                analysis={analysis}
                siteModel={siteModel}
                loading={analysisLoading}
                onRetried={() => {
                  setNotification({
                    type: "success",
                    title: "Retry Completed",
                    message: "Failed routes were re-crawled and SiteModel refreshed.",
                  });
                  void reloadAnalysis();
                }}
                onInspectSiteModel={() => setSiteModelOpen(true)}
                onError={showError}
              />

              <RepoFindingsPanel repositories={repositories} />
              <DiscoveredPagesTable routes={routes} pages={pages} />

              <CMSPlanApprovalPanel
                projectId={activeProjectId}
                hasSiteModel={Boolean(siteModel)}
                plan={cmsPlan}
                onPlanUpdated={(updatedPlan) => {
                  setCmsPlan(updatedPlan);
                  setNotification({
                    type: "info",
                    title: "CMSPlan Updated",
                    message: `CMSPlan v${updatedPlan.plan_version} is ${updatedPlan.status}.`,
                  });
                }}
                onError={showError}
              />

              <CMSWorkspace
                projectId={activeProjectId}
                plan={cmsPlan}
                user={user}
                onError={showError}
                onNotify={(title, message) =>
                  setNotification({ type: "success", title, message })
                }
              />
            </div>
          </div>
        )}
      </main>

      <SiteModelSummaryModal
        siteModel={siteModel}
        open={siteModelOpen}
        onClose={() => setSiteModelOpen(false)}
      />
    </div>
  );
}
