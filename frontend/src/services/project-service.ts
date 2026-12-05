import { apiRequest } from "@/lib/api-client";
import type { ApiEnvelope, ProjectRecord } from "@/types/cms";

export const projectService = {
  async listProjects(): Promise<{ items: ProjectRecord[]; total: number }> {
    const res = await apiRequest<ApiEnvelope<{ items: ProjectRecord[]; total: number }>>(
      "/projects"
    );
    return res.data;
  },

  async createProject(payload: {
    name: string;
    description?: string;
    website_url?: string;
    sitemap_url?: string;
    frontend_repository_url?: string;
    backend_repository_url?: string;
  }): Promise<ProjectRecord> {
    const res = await apiRequest<ApiEnvelope<ProjectRecord>>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },
};
