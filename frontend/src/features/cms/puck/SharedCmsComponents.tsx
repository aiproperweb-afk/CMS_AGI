"use client";

import React from "react";

export interface SharedBlockProps {
  heading?: string;
  subtitle?: string;
  body?: string;
  ctaLabel?: string;
  ctaHref?: string;
  backgroundImage?: string;
  columns?: string;
  itemsJson?: string;
  submitLabel?: string;
  successMessage?: string;
  [key: string]: unknown;
}

function parseItems(itemsJson?: string): Array<Record<string, unknown>> {
  if (!itemsJson) return [];
  try {
    const parsed = JSON.parse(itemsJson);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

/**
 * Single shared component renderer used identically in:
 * 1) Puck visual editor (<Puck>)
 * 2) Draft preview (<Render>)
 * 3) Published public renderer (<Render>)
 */
export function SharedCmsBlockRenderer({
  componentType,
  props,
}: {
  componentType: string;
  props: SharedBlockProps;
}) {
  const safeHref =
    typeof props.ctaHref === "string" &&
    (props.ctaHref.startsWith("/") ||
      props.ctaHref.startsWith("https://") ||
      props.ctaHref.startsWith("http://"))
      ? props.ctaHref
      : "#";

  if (componentType === "HeroSection") {
    return (
      <section className="rounded-xl border border-slate-700/80 bg-gradient-to-br from-slate-900 to-indigo-950/60 p-8 text-white">
        {typeof props.backgroundImage === "string" &&
          (props.backgroundImage.startsWith("/") || props.backgroundImage.startsWith("https://")) && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={props.backgroundImage} alt="" className="mb-4 h-auto w-full rounded-lg" />
          )}
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          {String(props.heading || "Welcome")}
        </h1>
        {props.subtitle && (
          <p className="mt-3 max-w-2xl text-sm text-slate-300">{String(props.subtitle)}</p>
        )}
        {props.ctaLabel && (
          <a
            href={safeHref}
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-500"
          >
            {String(props.ctaLabel)}
          </a>
        )}
      </section>
    );
  }

  if (
    ["ServiceGrid", "ProductGrid", "FeatureCardGrid", "PricingGrid", "BlogListSection", "FAQSection"].includes(
      componentType
    )
  ) {
    const items = parseItems(typeof props.itemsJson === "string" ? props.itemsJson : undefined);
    const colsClass = props.columns === "2" ? "sm:grid-cols-2" : "sm:grid-cols-3";
    return (
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-semibold text-white">
          {String(props.heading || componentType)}
        </h2>
        {items.length === 0 ? (
          <p className="mt-2 text-xs text-slate-400">
            Configure items JSON or bind collection items in {componentType}.
          </p>
        ) : (
          <div className={`mt-4 grid gap-3 ${colsClass}`}>
            {items.map((item, idx) => (
              <div
                key={idx}
                className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 text-xs text-slate-200"
              >
                <p className="font-semibold text-white">
                  {String(item.title || item.name || item.question || `Item ${idx + 1}`)}
                </p>
                {Boolean(item.description || item.summary || item.answer) && (
                  <p className="mt-1 text-slate-400">
                    {String(item.description || item.summary || item.answer)}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    );
  }

  if (componentType === "ContactFormSection") {
    return (
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-semibold text-white">
          {String(props.heading || "Contact Us")}
        </h2>
        <div className="mt-3 grid gap-2 sm:max-w-md">
          <input
            type="text"
            readOnly
            placeholder="Name"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300"
          />
          <input
            type="email"
            readOnly
            placeholder="Email"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-300"
          />
          <button
            type="button"
            className="w-fit rounded-lg bg-brand-600 px-4 py-2 text-xs font-medium text-white"
          >
            {String(props.submitLabel || "Send Message")}
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
      {props.heading && (
        <h2 className="text-lg font-semibold text-white">{String(props.heading)}</h2>
      )}
      {props.body && (
        <p className="mt-2 whitespace-pre-line text-sm text-slate-300">{String(props.body)}</p>
      )}
    </section>
  );
}
