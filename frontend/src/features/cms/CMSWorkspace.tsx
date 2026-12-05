"use client";

import { useCallback, useEffect, useState } from "react";
import { Database, FileText, Globe, Image as ImageIcon, LayoutGrid, Plus, Settings, Shield } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { PuckVisualEditor } from "@/features/cms/PuckVisualEditor";
import { cmsService } from "@/services/cms-service";
import type {
  CMSCollectionItem,
  CMSGlobalSettings,
  CMSMediaItem,
  CMSPageRecord,
  CMSPlan,
  CMSWorkspaceSummary,
  UserProfile,
} from "@/types/cms";

interface CMSWorkspaceProps {
  projectId: string | null;
  plan: CMSPlan | null;
  user: UserProfile;
  onError: (msg: string) => void;
  onNotify: (title: string, message: string) => void;
}

type WorkspaceTab = "overview" | "pages" | "collections" | "media" | "settings" | "roles";

export function CMSWorkspace({
  projectId,
  plan,
  user,
  onError,
  onNotify,
}: CMSWorkspaceProps) {
  const [tab, setTab] = useState<WorkspaceTab>("overview");
  const [summary, setSummary] = useState<CMSWorkspaceSummary | null>(null);
  const [pages, setPages] = useState<CMSPageRecord[]>([]);
  const [activePage, setActivePage] = useState<CMSPageRecord | null>(null);
  const [selectedCollection, setSelectedCollection] = useState<string>("");
  const [collectionItems, setCollectionItems] = useState<CMSCollectionItem[]>([]);
  const [mediaItems, setMediaItems] = useState<CMSMediaItem[]>([]);
  const [settings, setSettings] = useState<CMSGlobalSettings | null>(null);
  const [artifacts, setArtifacts] = useState<Record<string, unknown> | null>(null);

  // Forms
  const [newPageRoute, setNewPageRoute] = useState("");
  const [newPageTitle, setNewPageTitle] = useState("");
  const [newItemJson, setNewItemJson] = useState("{}");
  const [mediaFilename, setMediaFilename] = useState("");
  const [mediaMime, setMediaMime] = useState("image/png");
  const [mediaSourceUrl, setMediaSourceUrl] = useState("");
  const [siteTitleInput, setSiteTitleInput] = useState("");

  const role = user.role.toLowerCase();
  const canEdit = ["owner", "admin", "publisher", "editor", "member"].includes(role);
  const canPublish = ["owner", "admin", "publisher"].includes(role);
  const canManageConfig = ["owner", "admin"].includes(role);

  const loadWorkspace = useCallback(async () => {
    if (!projectId) return;
    try {
      const [ws, pageList, mediaList, settingsRes, artRes] = await Promise.all([
        cmsService.getWorkspace(projectId),
        cmsService.listPages(projectId),
        cmsService.listMedia(projectId),
        cmsService.getSettings(projectId),
        cmsService.getGeneratedArtifacts(projectId),
      ]);
      setSummary(ws);
      setPages(pageList);
      setActivePage((prev) =>
        prev ? pageList.find((p) => p.page_id === prev.page_id) || pageList[0] || null : pageList[0] || null
      );
      setMediaItems(mediaList);
      setSettings(settingsRes);
      setSiteTitleInput(settingsRes.site_title || "");
      setArtifacts(artRes);

      const firstCol = plan?.content_models[0]?.collection_name || "";
      if (firstCol && !selectedCollection) {
        setSelectedCollection(firstCol);
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to load CMS workspace");
    }
  }, [projectId, plan, selectedCollection, onError]);

  useEffect(() => {
    if (projectId && plan?.status === "approved") {
      void loadWorkspace();
    }
  }, [projectId, plan?.status, plan?.plan_version, loadWorkspace]);

  useEffect(() => {
    if (projectId && selectedCollection) {
      void cmsService
        .listCollectionItems(projectId, selectedCollection)
        .then(setCollectionItems)
        .catch(() => setCollectionItems([]));
    }
  }, [projectId, selectedCollection]);

  if (!projectId || !plan || plan.status !== "approved") {
    return null;
  }

  async function handleCreatePage(e: React.FormEvent) {
    e.preventDefault();
    if (!projectId) return;
    try {
      const created = await cmsService.createPage(projectId, {
        route: newPageRoute.trim(),
        title: newPageTitle.trim(),
      });
      setNewPageRoute("");
      setNewPageTitle("");
      setActivePage(created);
      onNotify("Page Created", `Draft page ${created.route} created.`);
      void loadWorkspace();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to create page");
    }
  }

  async function handleCreateCollectionItem(e: React.FormEvent) {
    e.preventDefault();
    if (!projectId || !selectedCollection) return;
    try {
      const parsed = JSON.parse(newItemJson);
      await cmsService.createCollectionItem(projectId, selectedCollection, {
        data: parsed,
        publish: false,
      });
      setNewItemJson("{}");
      const updated = await cmsService.listCollectionItems(projectId, selectedCollection);
      setCollectionItems(updated);
      onNotify("Item Saved", `Draft item added to ${selectedCollection}.`);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Invalid JSON or failed to create item");
    }
  }

  async function handleRegisterMedia(e: React.FormEvent) {
    e.preventDefault();
    if (!projectId) return;
    try {
      await cmsService.registerMedia(projectId, {
        filename: mediaFilename.trim(),
        mime_type: mediaMime,
        byte_size: 4096,
        source_url: mediaSourceUrl.trim() || undefined,
      });
      setMediaFilename("");
      setMediaSourceUrl("");
      onNotify("Media Registered", "Media metadata recorded under Hostinger CDN spec.");
      void loadWorkspace();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to register media");
    }
  }

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!projectId || !settings) return;
    try {
      const updated = await cmsService.updateSettings(projectId, {
        navigation: settings.navigation,
        footer_links: settings.footer_links,
        branding: settings.branding,
        site_title: siteTitleInput.trim() || undefined,
      });
      setSettings(updated);
      onNotify("Settings Saved", "Navigation & branding settings updated.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to save settings");
    }
  }

  const tabs: Array<{ id: WorkspaceTab; label: string; icon: React.ReactNode }> = [
    { id: "overview", label: "Overview", icon: <LayoutGrid className="h-3.5 w-3.5" /> },
    { id: "pages", label: `Pages & Puck (${pages.length})`, icon: <FileText className="h-3.5 w-3.5" /> },
    { id: "collections", label: `Collections (${plan.content_models.length})`, icon: <Database className="h-3.5 w-3.5" /> },
    { id: "media", label: `Media (${mediaItems.length})`, icon: <ImageIcon className="h-3.5 w-3.5" /> },
    { id: "settings", label: "Navigation & Settings", icon: <Settings className="h-3.5 w-3.5" /> },
    { id: "roles", label: "Users & Roles", icon: <Shield className="h-3.5 w-3.5" /> },
  ];

  return (
    <section className="rounded-2xl border border-emerald-500/30 bg-slate-900/80 p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">
            Generated Website CMS Workspace · {plan.project_name}
          </h2>
          <p className="text-xs text-slate-400">
            Role: <span className="font-semibold text-indigo-300">{user.role}</span> · Active Plan v{plan.plan_version}
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === t.id
                  ? "bg-brand-600 text-white"
                  : "border border-slate-800 bg-slate-950 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {t.icon}
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {tab === "overview" && summary && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-[11px] text-slate-500">Total Pages</p>
              <p className="mt-1 text-lg font-semibold text-white">{summary.total_pages}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-[11px] text-slate-500">Drafts</p>
              <p className="mt-1 text-lg font-semibold text-amber-300">{summary.draft_pages}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-[11px] text-slate-500">Published</p>
              <p className="mt-1 text-lg font-semibold text-emerald-300">{summary.published_pages}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-[11px] text-slate-500">Collections</p>
              <p className="mt-1 text-lg font-semibold text-indigo-300">{summary.total_collections}</p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
              <p className="text-[11px] text-slate-500">Hostinger CDN</p>
              <p className="mt-1 text-xs font-semibold text-slate-200">
                {summary.media_provider_configured ? "Configured" : "Metadata Only"}
              </p>
            </div>
          </div>

          {artifacts && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs">
              <p className="mb-2 font-semibold text-white">Generated Code Artifacts</p>
              <pre className="max-h-48 overflow-auto font-mono text-[11px] text-slate-400">
                {JSON.stringify(artifacts.generated_files || [], null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}

      {tab === "pages" && (
        <div className="space-y-4">
          {canEdit && (
            <form
              onSubmit={handleCreatePage}
              className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3"
            >
              <input
                type="text"
                required
                value={newPageRoute}
                onChange={(e) => setNewPageRoute(e.target.value)}
                placeholder="/new-page"
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
              />
              <input
                type="text"
                required
                value={newPageTitle}
                onChange={(e) => setNewPageTitle(e.target.value)}
                placeholder="Page Title"
                className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-500"
              >
                <Plus className="h-3.5 w-3.5" />
                Create Draft Page
              </button>
            </form>
          )}

          <div className="flex flex-wrap gap-2">
            {pages.map((pg) => (
              <button
                key={pg.page_id}
                type="button"
                onClick={() => setActivePage(pg)}
                className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs ${
                  activePage?.page_id === pg.page_id
                    ? "border-brand-500 bg-brand-500/15 text-white"
                    : "border-slate-800 bg-slate-950 text-slate-300"
                }`}
              >
                <span className="font-mono">{pg.route}</span>
                <StatusBadge value={pg.status} />
              </button>
            ))}
          </div>

          {activePage && (
            <PuckVisualEditor
              // Puck reads `data` only on mount, so each page needs its own editor instance.
              key={activePage.page_id}
              projectId={projectId}
              plan={plan}
              page={activePage}
              canEdit={canEdit}
              canPublish={canPublish}
              onPageUpdated={(updated) => {
                setActivePage(updated);
                onNotify("Page Updated", `${updated.route} (${updated.status}, v${updated.current_version})`);
                void loadWorkspace();
              }}
              onError={onError}
            />
          )}
        </div>
      )}

      {tab === "collections" && (
        <div className="space-y-4 text-xs">
          {plan.content_models.length === 0 ? (
            <p className="text-slate-400">No dynamic collections derived for this website.</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {plan.content_models.map((col) => (
                  <button
                    key={col.collection_name}
                    type="button"
                    onClick={() => setSelectedCollection(col.collection_name)}
                    className={`rounded-lg border px-3 py-1.5 font-mono ${
                      selectedCollection === col.collection_name
                        ? "border-brand-500 bg-brand-500/15 text-white"
                        : "border-slate-800 bg-slate-950 text-slate-300"
                    }`}
                  >
                    {col.collection_name}
                  </button>
                ))}
              </div>

              {selectedCollection && canEdit && (
                <form
                  onSubmit={handleCreateCollectionItem}
                  className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3"
                >
                  <p className="font-semibold text-slate-300">
                    Add Record to <span className="font-mono text-indigo-300">{selectedCollection}</span>
                  </p>
                  <textarea
                    rows={3}
                    value={newItemJson}
                    onChange={(e) => setNewItemJson(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2 font-mono text-xs text-white"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-brand-600 px-3 py-1.5 font-medium text-white hover:bg-brand-500"
                  >
                    Save Draft Item
                  </button>
                </form>
              )}

              <div className="space-y-2">
                {collectionItems.map((item) => (
                  <div
                    key={item.item_id}
                    className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 p-3"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-white">{item.item_id}</span>
                        <StatusBadge value={item.status} />
                      </div>
                      <pre className="mt-1 font-mono text-[11px] text-slate-400">
                        {JSON.stringify(item.draft_data)}
                      </pre>
                    </div>
                    {canPublish && item.status !== "published" && (
                      <button
                        type="button"
                        onClick={() =>
                          void cmsService
                            .publishCollectionItem(projectId, selectedCollection, item.item_id)
                            .then(() => cmsService.listCollectionItems(projectId, selectedCollection))
                            .then(setCollectionItems)
                            .catch((e) => onError(e.message))
                        }
                        className="rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] text-white"
                      >
                        Publish
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {tab === "media" && (
        <div className="space-y-4 text-xs">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-slate-300">
            <Globe className="mr-1.5 inline h-3.5 w-3.5 text-indigo-400" />
            {plan.media_architecture.status_note}
          </div>

          {canEdit && (
            <form
              onSubmit={handleRegisterMedia}
              className="grid gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 sm:grid-cols-4"
            >
              <input
                type="text"
                required
                value={mediaFilename}
                onChange={(e) => setMediaFilename(e.target.value)}
                placeholder="hero-banner.png"
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-white"
              />
              <select
                value={mediaMime}
                onChange={(e) => setMediaMime(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-white"
              >
                <option value="image/png">image/png</option>
                <option value="image/jpeg">image/jpeg</option>
                <option value="image/webp">image/webp</option>
                <option value="image/svg+xml">image/svg+xml</option>
              </select>
              <input
                type="url"
                value={mediaSourceUrl}
                onChange={(e) => setMediaSourceUrl(e.target.value)}
                placeholder="Optional https://source.example.com/img.png"
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-white"
              />
              <button
                type="submit"
                className="rounded-lg bg-brand-600 px-3 py-1.5 font-medium text-white hover:bg-brand-500"
              >
                Register Media
              </button>
            </form>
          )}

          <div className="space-y-2">
            {mediaItems.map((m) => (
              <div
                key={m.media_id}
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 p-3"
              >
                <div>
                  <p className="font-medium text-white">{m.filename}</p>
                  <p className="text-[11px] text-slate-400">
                    {m.mime_type} · {m.byte_size} bytes · {m.cdn_url || "No CDN URL yet"}
                  </p>
                </div>
                <StatusBadge value={m.upload_status} />
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "settings" && settings && (
        <form onSubmit={handleSaveSettings} className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block font-medium text-slate-300">Site Title</label>
            <input
              type="text"
              disabled={!canManageConfig}
              value={siteTitleInput}
              onChange={(e) => setSiteTitleInput(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white disabled:opacity-60"
            />
          </div>
          <div>
            <p className="mb-1 font-medium text-slate-300">
              Primary Navigation ({settings.navigation.length} items)
            </p>
            <pre className="max-h-40 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-slate-400">
              {JSON.stringify(settings.navigation, null, 2)}
            </pre>
          </div>
          {canManageConfig && (
            <button
              type="submit"
              className="rounded-lg bg-brand-600 px-3.5 py-2 font-medium text-white hover:bg-brand-500"
            >
              Save Settings
            </button>
          )}
        </form>
      )}

      {tab === "roles" && (
        <div className="grid gap-3 sm:grid-cols-2 text-xs">
          {plan.auth_and_permissions.roles.map((r) => (
            <div key={r.role} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <p className="font-semibold capitalize text-white">{r.role}</p>
              <p className="mt-0.5 text-slate-400">{r.description}</p>
              <p className="mt-2 font-mono text-[11px] text-indigo-300">
                {r.permissions.join(", ")}
              </p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
