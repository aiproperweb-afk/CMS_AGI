import { apiRequest } from "@/lib/api-client";
import type {
  AgentThread,
  ApiEnvelope,
  ApprovalRecord,
  WorkflowArtifacts,
  WorkflowGeneratePayload,
  WorkflowGenerateResponse,
} from "@/types/cms";

export const agentService = {
  async generateWorkflow(payload: WorkflowGeneratePayload): Promise<WorkflowGenerateResponse> {
    const res = await apiRequest<ApiEnvelope<WorkflowGenerateResponse>>("/agent/cms/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async listThreads(): Promise<AgentThread[]> {
    const res = await apiRequest<ApiEnvelope<AgentThread[]>>("/agent/threads");
    return res.data;
  },

  async getThread(threadId: string): Promise<AgentThread> {
    const res = await apiRequest<ApiEnvelope<AgentThread>>(`/agent/threads/${threadId}`);
    return res.data;
  },

  async resumeThread(
    threadId: string,
    payload: { action?: string; comment?: string } = {}
  ): Promise<AgentThread> {
    const res = await apiRequest<ApiEnvelope<AgentThread>>(`/agent/threads/${threadId}/resume`, {
      method: "POST",
      body: JSON.stringify({ action: payload.action || "continue", comment: payload.comment }),
    });
    return res.data;
  },

  async submitApproval(
    threadId: string,
    payload: { decision: "approve" | "reject" | "request_changes"; comment?: string }
  ): Promise<ApprovalRecord> {
    const res = await apiRequest<ApiEnvelope<ApprovalRecord>>(
      `/agent/threads/${threadId}/approval`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
    return res.data;
  },

  async getArtifacts(threadId: string): Promise<WorkflowArtifacts> {
    const res = await apiRequest<ApiEnvelope<WorkflowArtifacts>>(
      `/agent/threads/${threadId}/artifacts`
    );
    return res.data;
  },

  async listApprovals(): Promise<ApprovalRecord[]> {
    const res = await apiRequest<ApiEnvelope<ApprovalRecord[]>>("/approvals");
    return res.data;
  },
};
