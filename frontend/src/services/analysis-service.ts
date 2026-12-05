import { apiRequest } from "@/lib/api-client";
import type {
  AnalysisProgress,
  ApiEnvelope,
  DiscoveredRoute,
  PageAnalysis,
  RepositoryAnalysis,
  SiteModel,
} from "@/types/cms";

export const analysisService = {
  async getByThread(threadId: string): Promise<AnalysisProgress | null> {
    const res = await apiRequest<ApiEnvelope<AnalysisProgress | null>>(
      `/analyses/by-thread/${threadId}`
    );
    return res.data;
  },

  async getAnalysis(analysisId: string): Promise<AnalysisProgress> {
    const res = await apiRequest<ApiEnvelope<AnalysisProgress>>(`/analyses/${analysisId}`);
    return res.data;
  },

  async listRoutes(
    analysisId: string
  ): Promise<{ items: DiscoveredRoute[]; total: number }> {
    const res = await apiRequest<ApiEnvelope<{ items: DiscoveredRoute[]; total: number }>>(
      `/analyses/${analysisId}/routes`
    );
    return res.data;
  },

  async listPages(
    analysisId: string
  ): Promise<{ items: PageAnalysis[]; total: number }> {
    const res = await apiRequest<ApiEnvelope<{ items: PageAnalysis[]; total: number }>>(
      `/analyses/${analysisId}/pages`
    );
    return res.data;
  },

  async listRepositories(analysisId: string): Promise<RepositoryAnalysis[]> {
    const res = await apiRequest<ApiEnvelope<RepositoryAnalysis[]>>(
      `/analyses/${analysisId}/repositories`
    );
    return res.data;
  },

  async getSiteModel(analysisId: string): Promise<SiteModel> {
    const res = await apiRequest<ApiEnvelope<SiteModel>>(
      `/analyses/${analysisId}/site-model`
    );
    return res.data;
  },

  async retryFailed(analysisId: string): Promise<AnalysisProgress> {
    const res = await apiRequest<ApiEnvelope<AnalysisProgress>>(
      `/analyses/${analysisId}/retry`,
      { method: "POST" }
    );
    return res.data;
  },
};
