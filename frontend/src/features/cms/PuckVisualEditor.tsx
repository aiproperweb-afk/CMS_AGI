"use client";

import { useEffect, useMemo, useState } from "react";
import { Puck, Render, type Data } from "@puckeditor/core";
import "@puckeditor/core/puck.css";
import { Eye, History, RotateCcw, Save, UploadCloud, XCircle } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { buildPuckConfigFromPlan } from "@/features/cms/puck/buildPuckConfig";
import { formatTimestamp } from "@/lib/formatters";
import { cmsService } from "@/services/cms-service";
import type { CMSPageRecord, CMSPageVersion, CMSPlan } from "@/types/cms";

interface PuckVisualEditorProps {
  projectId: string;
  plan: CMSPlan | null;
  page: CMSPageRecord;
  canEdit: boolean;
  canPublish: boolean;
  onPageUpdated: (page: CMSPageRecord) => void;
  onError: (msg: string) => void;
}

export function PuckVisualEditor({
  projectId,
  plan,
  page,
  canEdit,
  canPublish,
  onPageUpdated,
  onError,
}: PuckVisualEditorProps) {
  const puckConfig = useMemo(() => buildPuckConfigFromPlan(plan), [plan]);
  const [editorData, setEditorData] = useState<Data>(page.draft_data as Data);
  const [mode, setMode] = useState<"editor" | "preview" | "versions">("editor");
  const [versions, setVersions] = useState<CMSPageVersion[]>([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setEditorData(page.draft_data as Data);
  }, [page.page_id, page.current_version, page.draft_data]);

  async function handleSaveDraft(dataToSave?: Data) {
    setSaving(true);
    try {
      const updated = await cmsService.savePageDraft(projectId, page.page_id, {
        puck_data: (dataToSave || editorData) as unknown as Record<string, unknown>,
        change_note: "Updated in Puck visual editor",
      });
      onPageUpdated(updated);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to save draft");
    } finally {
      setSaving(false);
    }
  }

  async function handlePublish() {
    setSaving(true);
    try {
      const updated = await cmsService.publishPage(projectId, page.page_id);
      onPageUpdated(updated);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to publish page");
    } finally {
      setSaving(false);
    }
  }

  async function handleUnpublish() {
    setSaving(true);
    try {
      const updated = await cmsService.unpublishPage(projectId, page.page_id);
      onPageUpdated(updated);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to unpublish page");
    } finally {
      setSaving(false);
    }
  }

  async function openVersions() {
    setMode("versions");
    try {
      const list = await cmsService.listPageVersions(projectId, page.page_id);
      setVersions(list);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to load version history");
    }
  }

  async function handleRestore(versionNumber: number) {
    setSaving(true);
    try {
      const restored = await cmsService.restorePageVersion(
        projectId,
        page.page_id,
        versionNumber
      );
      setEditorData(restored.draft_data as Data);
      onPageUpdated(restored);
      setMode("editor");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to restore version");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h4 className="text-sm font-semibold text-white">{page.title}</h4>
            <StatusBadge value={page.status} />
            <span className="font-mono text-[11px] text-slate-400">
              {page.route} · v{page.current_version}
            </span>
          </div>
          <p className="text-[11px] text-slate-500">
            Saving stores a draft version only. Publishing updates the public renderer explicitly.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setMode(mode === "preview" ? "editor" : "preview")}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <Eye className="h-3.5 w-3.5" />
            {mode === "preview" ? "Back to Editor" : "Preview Draft"}
          </button>
          <button
            type="button"
            onClick={() => void openVersions()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <History className="h-3.5 w-3.5" />
            Versions
          </button>
          {canEdit && (
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSaveDraft()}
              className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-500 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? "Saving..." : "Save Draft"}
            </button>
          )}
          {canPublish && (
            <>
              <button
                type="button"
                disabled={saving}
                onClick={() => void handlePublish()}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                <UploadCloud className="h-3.5 w-3.5" />
                Publish
              </button>
              {page.status === "published" && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => void handleUnpublish()}
                  className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                >
                  <XCircle className="h-3.5 w-3.5" />
                  Unpublish
                </button>
              )}
            </>
          )}
        </div>
      </div>

      {mode === "preview" ? (
        <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-950 p-6">
          <div className="text-[11px] font-medium uppercase tracking-wider text-amber-300">
            Draft Preview (using identical shared component renderer)
          </div>
          <Render config={puckConfig} data={editorData} />
        </div>
      ) : mode === "versions" ? (
        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="mb-2 flex items-center justify-between">
            <h5 className="text-xs font-semibold text-white">Page Version History</h5>
            <button
              type="button"
              onClick={() => setMode("editor")}
              className="text-xs text-indigo-400 hover:text-indigo-300"
            >
              Return to Editor
            </button>
          </div>
          {versions.map((ver) => (
            <div
              key={ver.version_id}
              className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs"
            >
              <div>
                <span className="font-mono font-semibold text-white">v{ver.version_number}</span>
                <span className="ml-2 text-slate-300">{ver.change_note || ver.title}</span>
                <span className="ml-2 text-[11px] text-slate-500">
                  {formatTimestamp(ver.created_at)}
                </span>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() => void handleRestore(ver.version_number)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-indigo-300 hover:bg-slate-800"
                >
                  <RotateCcw className="h-3 w-3" />
                  Restore to Draft
                </button>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="h-[620px] overflow-hidden rounded-xl border border-slate-800 bg-white text-slate-900">
          <Puck
            config={puckConfig}
            data={editorData}
            onChange={(nextData) => setEditorData(nextData)}
            onPublish={(nextData) => void handleSaveDraft(nextData)}
          />
        </div>
      )}
    </div>
  );
}
