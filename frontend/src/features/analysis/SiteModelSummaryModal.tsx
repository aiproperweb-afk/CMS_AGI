"use client";

import { X } from "lucide-react";

import type { SiteModel } from "@/types/cms";

interface SiteModelSummaryModalProps {
  siteModel: SiteModel | null;
  open: boolean;
  onClose: () => void;
}

export function SiteModelSummaryModal({
  siteModel,
  open,
  onClose,
}: SiteModelSummaryModalProps) {
  if (!open || !siteModel) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
    >
      <div className="flex max-h-[85vh] w-full max-w-4xl flex-col rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <div>
            <h3 className="text-base font-semibold text-white">Unified SiteModel Summary</h3>
            <p className="font-mono text-[11px] text-slate-400">
              {siteModel.site_model_id} · Confidence {Math.round(siteModel.analysis_confidence * 100)}%
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            aria-label="Close SiteModel summary"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5 text-xs">
          {siteModel.missing_information.length > 0 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-amber-200">
              <p className="font-semibold">Missing Information / Gaps</p>
              <ul className="mt-1 list-disc pl-5">
                {siteModel.missing_information.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
            <p className="mb-2 font-semibold text-slate-300">Validated SiteModel Payload</p>
            <pre className="max-h-96 overflow-auto font-mono text-[11px] text-slate-300">
              {JSON.stringify(siteModel, null, 2)}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
