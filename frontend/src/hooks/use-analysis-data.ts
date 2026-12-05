"use client";

import { useCallback, useEffect, useState } from "react";

import { analysisService } from "@/services/analysis-service";
import type {
  AnalysisProgress,
  DiscoveredRoute,
  PageAnalysis,
  RepositoryAnalysis,
  SiteModel,
} from "@/types/cms";

export function useAnalysisData(threadId?: string | null, analysisIdHint?: string | null) {
  const [analysis, setAnalysis] = useState<AnalysisProgress | null>(null);
  const [routes, setRoutes] = useState<DiscoveredRoute[]>([]);
  const [pages, setPages] = useState<PageAnalysis[]>([]);
  const [repositories, setRepositories] = useState<RepositoryAnalysis[]>([]);
  const [siteModel, setSiteModel] = useState<SiteModel | null>(null);
  const [loading, setLoading] = useState<boolean>(false);

  const loadAnalysis = useCallback(async () => {
    if (!threadId && !analysisIdHint) {
      setAnalysis(null);
      setRoutes([]);
      setPages([]);
      setRepositories([]);
      setSiteModel(null);
      return;
    }

    setLoading(true);
    try {
      const progress = analysisIdHint
        ? await analysisService.getAnalysis(analysisIdHint)
        : threadId
          ? await analysisService.getByThread(threadId)
          : null;

      setAnalysis(progress);
      if (!progress) {
        setRoutes([]);
        setPages([]);
        setRepositories([]);
        setSiteModel(null);
        return;
      }

      const [routesRes, pagesRes, reposRes] = await Promise.all([
        analysisService.listRoutes(progress.analysis_id),
        analysisService.listPages(progress.analysis_id),
        analysisService.listRepositories(progress.analysis_id),
      ]);
      setRoutes(routesRes.items);
      setPages(pagesRes.items);
      setRepositories(reposRes);

      if (progress.site_model_id) {
        const sm = await analysisService.getSiteModel(progress.analysis_id);
        setSiteModel(sm);
      } else {
        setSiteModel(null);
      }
    } catch {
      setAnalysis(null);
    } finally {
      setLoading(false);
    }
  }, [threadId, analysisIdHint]);

  useEffect(() => {
    void loadAnalysis();
  }, [loadAnalysis]);

  return {
    analysis,
    routes,
    pages,
    repositories,
    siteModel,
    loading,
    reloadAnalysis: loadAnalysis,
  };
}
