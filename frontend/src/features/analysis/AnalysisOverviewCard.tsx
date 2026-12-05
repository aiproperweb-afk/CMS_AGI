"use client";

import { useState } from "react";
import { AlertTriangle, FileJson, Globe, RefreshCw } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { analysisService } from "@/services/analysis-service";
import type { AnalysisProgress, SiteModel } from "@/types/cms";

interface AnalysisOverviewCardProps {
  analysis: AnalysisProgress | null;
  siteModel: SiteModel | null;
  loading: boolean;
  onRetried: () => void;
  onInspectSiteModel: () => void;
  onError: (msg: string) => void;
}

export function AnalysisOverviewCard({
  analysis,
  siteModel,
  loading,
  onRetried,
  onInspectSiteModel,
  onError,
}: AnalysisOverviewCardProps) {
  const [retrying, setRetrying] = useState(false);

  if (loading) {
    return (
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 text-xs text-slate-400">
        Loading Phase 2 website and repository analysis...
      </section>
    );
  }

  if (!analysis) {
    return (
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="text-base font-semibold text-white">Phase 2 Analysis Explorer</h2>
        <p className="mt-1 text-xs text-slate-400">
          Select or complete a workflow thread to inspect sitemap discovery, crawled pages, repository findings, and the unified SiteModel.
        </p>
      </section>
    );
  }

  async function handleRetry() {
    if (!analysis) return;
    setRetrying(true);
    try {
      await analysisService.retryFailed(analysis.analysis_id);
      onRetried();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to retry analysis routes");
    } finally {
      setRetrying(false);
    }
  }

  const confidencePct = Math.round((analysis.analysis_confidence || 0) * 100);

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-white">Phase 2 Analysis Overview</h2>
            <StatusBadge value={analysis.status} />
          </div>
          <p className="mt-0.5 font-mono text-[11px] text-slate-500">
            {analysis.analysis_id} · Stage: {analysis.current_stage}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {analysis.routes_failed > 0 && (
            <button
              type="button"
              disabled={retrying}
              onClick={handleRetry}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 transition hover:bg-amber-500/20 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${retrying ? "animate-spin" : ""}`} />
              {retrying ? "Retrying..." : `Retry ${analysis.routes_failed} Failed`}
            </button>
          )}
          {siteModel && (
            <button
              type="button"
              onClick={onInspectSiteModel}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-brand-500"
            >
              <FileJson className="h-3.5 w-3.5" />
              Inspect SiteModel
            </button>
          )}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-500">Discovered Routes</p>
          <p className="mt-1 text-lg font-semibold text-white">{analysis.total_routes_discovered}</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-500">Crawled / Classified</p>
          <p className="mt-1 text-lg font-semibold text-emerald-300">
            {analysis.routes_crawled} / {analysis.pages_classified}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-500">Failed Pages</p>
          <p className={`mt-1 text-lg font-semibold ${analysis.routes_failed > 0 ? "text-rose-300" : "text-slate-300"}`}>
            {analysis.routes_failed}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
          <p className="text-[11px] text-slate-500">Confidence</p>
          <p className="mt-1 text-lg font-semibold text-indigo-300">{confidencePct}%</p>
        </div>
      </div>

      {analysis.sitemap_info && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/50 px-3.5 py-2.5 text-xs text-slate-300">
          <Globe className="h-4 w-4 text-indigo-400" />
          <span>
            robots.txt: <strong>{analysis.sitemap_info.robots_txt_found ? "Found" : "Not found"}</strong>
          </span>
          <span>·</span>
          <span>
            Sitemaps parsed: <strong>{analysis.sitemap_info.parsed_sitemaps.length}</strong>
          </span>
          {analysis.sitemap_info.sitemap_index_detected && (
            <>
              <span>·</span>
              <span className="text-indigo-300">Sitemap Index Detected</span>
            </>
          )}
        </div>
      )}

      {analysis.warnings.length > 0 && (
        <div className="mt-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          <p className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-3.5 w-3.5" />
            Analysis Warnings ({analysis.warnings.length})
          </p>
          <ul className="mt-1 list-disc pl-5 opacity-90">
            {analysis.warnings.slice(0, 5).map((warn, idx) => (
              <li key={idx}>{warn}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
