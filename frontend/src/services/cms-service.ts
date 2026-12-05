import { apiRequest } from "@/lib/api-client";
import type {
  ApiEnvelope,
  CMSCollectionItem,
  CMSGlobalSettings,
  CMSMediaItem,
  CMSPageRecord,
  CMSPageVersion,
  CMSPlan,
  CMSWorkspaceSummary,
} from "@/types/cms";

export const cmsService = {
  async generatePlan(projectId: string): Promise<CMSPlan> {
    const res = await apiRequest<ApiEnvelope<CMSPlan>>(`/cms/projects/${projectId}/plan`, {
      method: "POST",
    });
    return res.data;
  },

  async getLatestPlan(projectId: string): Promise<CMSPlan | null> {
    try {
      const res = await apiRequest<ApiEnvelope<CMSPlan>>(`/cms/projects/${projectId}/plan`);
      return res.data;
    } catch {
      return null;
    }
  },

  async submitPlanApproval(
    cmsPlanId: string,
    payload: {
      decision: "approve" | "reject" | "request_modifications";
      plan_version: number;
      plan_hash: string;
      comment?: string;
      requested_changes?: Record<string, unknown>;
    }
  ): Promise<{ decision: string; plan: CMSPlan; generated: Record<string, unknown> | null }> {
    const res = await apiRequest<
      ApiEnvelope<{ decision: string; plan: CMSPlan; generated: Record<string, unknown> | null }>
    >(`/cms/plans/${cmsPlanId}/approval`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async getGeneratedArtifacts(projectId: string): Promise<Record<string, unknown> | null> {
    const res = await apiRequest<ApiEnvelope<Record<string, unknown> | null>>(
      `/cms/projects/${projectId}/generated-artifacts`
    );
    return res.data;
  },

  async getWorkspace(projectId: string): Promise<CMSWorkspaceSummary> {
    const res = await apiRequest<ApiEnvelope<CMSWorkspaceSummary>>(`/cms/${projectId}/workspace`);
    return res.data;
  },

  async listPages(projectId: string): Promise<CMSPageRecord[]> {
    const res = await apiRequest<ApiEnvelope<CMSPageRecord[]>>(`/cms/${projectId}/pages`);
    return res.data;
  },

  async createPage(
    projectId: string,
    payload: { route: string; title: string; page_type?: string; template_name?: string }
  ): Promise<CMSPageRecord> {
    const res = await apiRequest<ApiEnvelope<CMSPageRecord>>(`/cms/${projectId}/pages`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async savePageDraft(
    projectId: string,
    pageId: string,
    payload: { title?: string; puck_data: Record<string, unknown>; change_note?: string }
  ): Promise<CMSPageRecord> {
    const res = await apiRequest<ApiEnvelope<CMSPageRecord>>(`/cms/${projectId}/pages/${pageId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async publishPage(projectId: string, pageId: string): Promise<CMSPageRecord> {
    const res = await apiRequest<ApiEnvelope<CMSPageRecord>>(
      `/cms/${projectId}/pages/${pageId}/publish`,
      { method: "POST" }
    );
    return res.data;
  },

  async unpublishPage(projectId: string, pageId: string): Promise<CMSPageRecord> {
    const res = await apiRequest<ApiEnvelope<CMSPageRecord>>(
      `/cms/${projectId}/pages/${pageId}/unpublish`,
      { method: "POST" }
    );
    return res.data;
  },

  async listPageVersions(projectId: string, pageId: string): Promise<CMSPageVersion[]> {
    const res = await apiRequest<ApiEnvelope<CMSPageVersion[]>>(
      `/cms/${projectId}/pages/${pageId}/versions`
    );
    return res.data;
  },

  async restorePageVersion(
    projectId: string,
    pageId: string,
    versionNumber: number
  ): Promise<CMSPageRecord> {
    const res = await apiRequest<ApiEnvelope<CMSPageRecord>>(
      `/cms/${projectId}/pages/${pageId}/versions/${versionNumber}/restore`,
      { method: "POST" }
    );
    return res.data;
  },

  async listCollectionItems(
    projectId: string,
    collectionName: string
  ): Promise<CMSCollectionItem[]> {
    const res = await apiRequest<ApiEnvelope<CMSCollectionItem[]>>(
      `/cms/${projectId}/collections/${collectionName}/items`
    );
    return res.data;
  },

  async createCollectionItem(
    projectId: string,
    collectionName: string,
    payload: { data: Record<string, unknown>; slug?: string; publish?: boolean }
  ): Promise<CMSCollectionItem> {
    const res = await apiRequest<ApiEnvelope<CMSCollectionItem>>(
      `/cms/${projectId}/collections/${collectionName}/items`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
    return res.data;
  },

  async publishCollectionItem(
    projectId: string,
    collectionName: string,
    itemId: string
  ): Promise<CMSCollectionItem> {
    const res = await apiRequest<ApiEnvelope<CMSCollectionItem>>(
      `/cms/${projectId}/collections/${collectionName}/items/${itemId}/publish`,
      { method: "POST" }
    );
    return res.data;
  },

  async deleteCollectionItem(
    projectId: string,
    collectionName: string,
    itemId: string
  ): Promise<void> {
    await apiRequest(`/cms/${projectId}/collections/${collectionName}/items/${itemId}`, {
      method: "DELETE",
    });
  },

  async listMedia(projectId: string): Promise<CMSMediaItem[]> {
    const res = await apiRequest<ApiEnvelope<CMSMediaItem[]>>(`/cms/${projectId}/media`);
    return res.data;
  },

  async registerMedia(
    projectId: string,
    payload: {
      filename: string;
      mime_type: string;
      byte_size: number;
      source_url?: string;
      alt_text?: string;
    }
  ): Promise<CMSMediaItem> {
    const res = await apiRequest<ApiEnvelope<CMSMediaItem>>(`/cms/${projectId}/media`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async getSettings(projectId: string): Promise<CMSGlobalSettings> {
    const res = await apiRequest<ApiEnvelope<CMSGlobalSettings>>(`/cms/${projectId}/settings`);
    return res.data;
  },

  async updateSettings(
    projectId: string,
    payload: {
      navigation: Array<{ label: string; href: string }>;
      footer_links: Array<{ label: string; href: string }>;
      branding: Record<string, unknown>;
      site_title?: string;
    }
  ): Promise<CMSGlobalSettings> {
    const res = await apiRequest<ApiEnvelope<CMSGlobalSettings>>(`/cms/${projectId}/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    return res.data;
  },
};
