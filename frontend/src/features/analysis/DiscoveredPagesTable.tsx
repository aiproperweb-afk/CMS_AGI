"use client";

import { StatusBadge } from "@/components/StatusBadge";
import type { DiscoveredRoute, PageAnalysis } from "@/types/cms";

interface DiscoveredPagesTableProps {
  routes: DiscoveredRoute[];
  pages: PageAnalysis[];
}

export function DiscoveredPagesTable({ routes, pages }: DiscoveredPagesTableProps) {
  const pagesByUrl = new Map(pages.map((p) => [p.canonical_url, p]));

  if (routes.length === 0 && pages.length === 0) {
    return null;
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-white">Discovered Routes &amp; Page Classifications</h3>
        <p className="text-xs text-slate-400">
          Evidence-backed crawl status, classified page types, and extracted structural blocks
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-500">
            <tr>
              <th className="py-2 pr-3">Route</th>
              <th className="py-2 pr-3">Source</th>
              <th className="py-2 pr-3">Crawl</th>
              <th className="py-2 pr-3">Page Type</th>
              <th className="py-2 pr-3">Confidence</th>
              <th className="py-2">Sections / Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {routes.map((route) => {
              const page = pagesByUrl.get(route.canonical_url);
              return (
                <tr key={route.route_id} className="text-slate-300">
                  <td className="py-2.5 pr-3 font-mono text-[11px] text-white">
                    <div>{route.path}</div>
                    {page?.title && (
                      <div className="font-sans text-[11px] text-slate-400">{page.title}</div>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 capitalize text-slate-400">
                    {route.source.replace(/_/g, " ")}
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={route.crawl_status} />
                  </td>
                  <td className="py-2.5 pr-3">
                    {page ? (
                      <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium capitalize text-indigo-300">
                        {page.page_type.replace(/_/g, " ")}
                      </span>
                    ) : (
                      <span className="text-slate-500">—</span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-300">
                    {page ? `${Math.round(page.classification_confidence * 100)}%` : "—"}
                  </td>
                  <td className="py-2.5 text-[11px] text-slate-400">
                    {route.error_message ? (
                      <span className="text-rose-300">{route.error_message}</span>
                    ) : page ? (
                      <span>
                        {page.sections.length} section(s), {page.forms.length} form(s), {page.media.length} asset(s)
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
