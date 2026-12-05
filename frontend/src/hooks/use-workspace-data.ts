"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { agentService } from "@/services/agent-service";
import { projectService } from "@/services/project-service";
import type {
  AgentThread,
  ApprovalRecord,
  ProjectRecord,
  WorkflowArtifacts,
} from "@/types/cms";

export function useWorkspaceData(isAuthenticated: boolean) {
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [threads, setThreads] = useState<AgentThread[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(null);
  const selectedThreadIdRef = useRef<string | null>(null);
  const [selectedThread, setSelectedThread] = useState<AgentThread | null>(null);
  const [selectedArtifacts, setSelectedArtifacts] = useState<WorkflowArtifacts | null>(null);
  const [busy, setBusy] = useState<boolean>(false);

  const refreshAll = useCallback(
    async (focusThreadId?: string) => {
      if (!isAuthenticated) {
        setProjects([]);
        setThreads([]);
        setApprovals([]);
        setSelectedThreadId(null);
        selectedThreadIdRef.current = null;
        setSelectedThread(null);
        setSelectedArtifacts(null);
        return;
      }

      setBusy(true);
      try {
        const [projRes, threadList, approvalList] = await Promise.all([
          projectService.listProjects(),
          agentService.listThreads(),
          agentService.listApprovals(),
        ]);
        setProjects(projRes.items);
        setThreads(threadList);
        setApprovals(approvalList);

        const targetId =
          focusThreadId || selectedThreadIdRef.current || threadList[0]?.thread_id || null;
        if (targetId) {
          selectedThreadIdRef.current = targetId;
          setSelectedThreadId(targetId);
          const [detail, artifacts] = await Promise.all([
            agentService.getThread(targetId),
            agentService.getArtifacts(targetId),
          ]);
          setSelectedThread(detail);
          setSelectedArtifacts(artifacts);
        }
      } finally {
        setBusy(false);
      }
    },
    [isAuthenticated]
  );

  const selectThread = useCallback(async (threadId: string) => {
    selectedThreadIdRef.current = threadId;
    setSelectedThreadId(threadId);
    const [detail, artifacts] = await Promise.all([
      agentService.getThread(threadId),
      agentService.getArtifacts(threadId),
    ]);
    setSelectedThread(detail);
    setSelectedArtifacts(artifacts);
  }, []);

  useEffect(() => {
    if (isAuthenticated) {
      void refreshAll();
    }
  }, [isAuthenticated, refreshAll]);

  return {
    projects,
    threads,
    approvals,
    selectedThreadId,
    selectedThread,
    selectedArtifacts,
    busy,
    refreshAll,
    selectThread,
  };
}
