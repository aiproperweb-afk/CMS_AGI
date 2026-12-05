"""Read-only Playwright DOM structure extraction script and normalizer."""

from typing import Any
from urllib.parse import urljoin, urlparse

from app.core.exceptions import AppException
from app.utils.url_utils import extract_domain, normalize_url
from app.utils.validators import assert_safe_public_url

EXTRACT_DOM_STRUCTURE_JS = r"""
() => {
  const cleanText = (el) => (el?.innerText || el?.textContent || '').replace(/\s+/g, ' ').trim();
  const isVisible = (el) => {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    return style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0';
  };

  const title = document.title ? document.title.trim() : null;
  const metaDescEl = document.querySelector('meta[name="description"]');
  const metaDescription = metaDescEl ? (metaDescEl.getAttribute('content') || '').trim() : null;
  const viewportMeta = document.querySelector('meta[name="viewport"]');

  const headings = Array.from(document.querySelectorAll('h1, h2, h3, h4, h5, h6'))
    .filter(isVisible)
    .slice(0, 60)
    .map((h) => ({
      level: Number(h.tagName.substring(1)),
      text: cleanText(h).slice(0, 200),
    }))
    .filter((h) => h.text.length > 0);

  const navLinks = [];
  const seenNav = new Set();
  document.querySelectorAll('header a[href], nav a[href]').forEach((a) => {
    const text = cleanText(a).slice(0, 80);
    const href = a.getAttribute('href') || '';
    if (text && href && !seenNav.has(href) && navLinks.length < 40) {
      seenNav.add(href);
      navLinks.push({ label: text, href });
    }
  });

  const headerEl = document.querySelector('header');
  const footerEl = document.querySelector('footer');
  const headerSummary = {
    present: Boolean(headerEl),
    nav_link_count: navLinks.length,
    has_search: Boolean(headerEl && headerEl.querySelector('input[type="search"], [role="search"]')),
  };
  const footerLinksCount = footerEl ? footerEl.querySelectorAll('a[href]').length : 0;
  const footerSummary = {
    present: Boolean(footerEl),
    link_count: footerLinksCount,
    text_preview: footerEl ? cleanText(footerEl).slice(0, 240) : null,
  };

  const forms = Array.from(document.querySelectorAll('form'))
    .slice(0, 20)
    .map((form) => {
      const fields = Array.from(form.querySelectorAll('input, textarea, select'))
        .slice(0, 30)
        .map((field) => {
          const id = field.getAttribute('id');
          const labelEl = id ? document.querySelector(`label[for="${CSS.escape(id)}"]`) : field.closest('label');
          return {
            name: field.getAttribute('name') || id || null,
            field_type: (field.getAttribute('type') || field.tagName).toLowerCase(),
            label: labelEl ? cleanText(labelEl).slice(0, 100) : (field.getAttribute('placeholder') || null),
            required: field.hasAttribute('required'),
          };
        });
      return {
        action: form.getAttribute('action') || null,
        method: (form.getAttribute('method') || 'get').toLowerCase(),
        fields,
      };
    });

  const tablesCount = document.querySelectorAll('table').length;

  const media = [];
  const seenMedia = new Set();
  document.querySelectorAll('img[src], video source[src], video[src]').forEach((el) => {
    const src = el.getAttribute('src') || '';
    if (!src || src.startsWith('data:') || seenMedia.has(src) || media.length >= 50) return;
    seenMedia.add(src);
    media.push({
      src,
      alt: el.getAttribute('alt') ? el.getAttribute('alt').trim().slice(0, 160) : null,
      media_type: el.tagName.toLowerCase() === 'img' ? 'image' : 'video',
    });
  });

  const buttonsAndCtas = [];
  const seenCta = new Set();
  document.querySelectorAll('button, a[role="button"], input[type="submit"], a.btn, a.button').forEach((el) => {
    const label = (cleanText(el) || el.getAttribute('value') || '').slice(0, 80);
    if (label && !seenCta.has(label) && buttonsAndCtas.length < 30) {
      seenCta.add(label);
      buttonsAndCtas.push(label);
    }
  });

  const internalLinks = [];
  const seenLinks = new Set();
  document.querySelectorAll('a[href]').forEach((a) => {
    const href = a.getAttribute('href') || '';
    if (!href || href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return;
    if (!seenLinks.has(href) && internalLinks.length < 100) {
      seenLinks.add(href);
      internalLinks.push(href);
    }
  });

  const mainRoot = document.querySelector('main') || document.body;
  const candidateBlocks = mainRoot
    ? Array.from(mainRoot.querySelectorAll('section, article, [role="region"]'))
    : [];
  const sections = [];
  const blocksToInspect = candidateBlocks.length > 0 ? candidateBlocks : (mainRoot ? Array.from(mainRoot.children) : []);

  blocksToInspect
    .filter((el) => isVisible(el) && !['HEADER', 'FOOTER', 'NAV', 'SCRIPT', 'STYLE', 'NOSCRIPT'].includes(el.tagName))
    .slice(0, 25)
    .forEach((el, idx) => {
      const text = cleanText(el);
      if (text.length < 10 && !el.querySelector('form, table, img')) return;
      const headingEl = el.querySelector('h1, h2, h3');
      const heading = headingEl ? cleanText(headingEl).slice(0, 140) : null;
      const cardChildren = el.querySelectorAll('article, .card, [class*="card"], li').length;
      const hasForm = Boolean(el.querySelector('form'));
      const hasTable = Boolean(el.querySelector('table'));
      const lowerText = text.toLowerCase();

      let sectionType = 'content';
      if (idx === 0 && (el.querySelector('h1') || lowerText.includes('get started'))) {
        sectionType = 'hero';
      } else if (hasForm) {
        sectionType = 'form';
      } else if (hasTable) {
        sectionType = 'table';
      } else if (cardChildren >= 3) {
        if (lowerText.includes('price') || lowerText.includes('$')) {
          sectionType = 'pricing_grid';
        } else if (lowerText.includes('product') || lowerText.includes('add to cart')) {
          sectionType = 'product_list';
        } else if (lowerText.includes('service')) {
          sectionType = 'service_list';
        } else if (el.querySelectorAll('article').length >= 2) {
          sectionType = 'blog_list';
        } else {
          sectionType = 'cards_grid';
        }
      }

      const ctas = Array.from(el.querySelectorAll('button, a[role="button"], a.btn, a.button'))
        .map((c) => cleanText(c).slice(0, 60))
        .filter(Boolean)
        .slice(0, 5);

      sections.push({
        section_type: sectionType,
        heading,
        summary: text.slice(0, 240),
        item_count: cardChildren,
        repeated_pattern: cardChildren >= 3,
        cta_labels: ctas,
      });
    });

  const responsiveSignals = {
    has_viewport_meta: Boolean(viewportMeta),
    viewport_width: window.innerWidth,
    scroll_width: document.documentElement ? document.documentElement.scrollWidth : window.innerWidth,
    horizontal_overflow: document.documentElement
      ? document.documentElement.scrollWidth > window.innerWidth + 2
      : false,
  };

  return {
    title,
    meta_description: metaDescription,
    headings,
    navigation_links: navLinks,
    header_summary: headerSummary,
    footer_summary: footerSummary,
    sections,
    forms,
    tables_count: tablesCount,
    media,
    buttons_and_ctas: buttonsAndCtas,
    internal_links: internalLinks,
    responsive_signals: responsiveSignals,
  };
}
"""


def normalize_extracted_dom(raw_dom: dict[str, Any], page_url: str) -> dict[str, Any]:
    """Resolve relative links/media against page_url and enforce SSRF + same-domain filtering."""
    base_domain = extract_domain(page_url)

    normalized_links: list[str] = []
    seen_links: set[str] = set()
    for href in raw_dom.get("internal_links") or []:
        resolved = urljoin(page_url, str(href))
        try:
            safe_url = assert_safe_public_url(resolved, resolve_dns=False)
        except AppException:
            continue
        if extract_domain(safe_url) != base_domain:
            continue
        canonical = normalize_url(safe_url)
        if canonical not in seen_links:
            seen_links.add(canonical)
            normalized_links.append(canonical)

    normalized_nav: list[dict[str, str]] = []
    for item in raw_dom.get("navigation_links") or []:
        href = urljoin(page_url, str(item.get("href") or ""))
        parsed = urlparse(href)
        normalized_nav.append(
            {
                "label": str(item.get("label") or "").strip(),
                "href": parsed.path or "/",
            }
        )

    normalized_media: list[dict[str, Any]] = []
    for media_item in raw_dom.get("media") or []:
        src = urljoin(page_url, str(media_item.get("src") or ""))
        try:
            safe_src = assert_safe_public_url(src, resolve_dns=False)
        except AppException:
            continue
        normalized_media.append(
            {
                "src": safe_src,
                "alt": media_item.get("alt"),
                "media_type": media_item.get("media_type", "image"),
                "hostinger_cdn_ready": True,
            }
        )

    return {
        "title": raw_dom.get("title"),
        "meta_description": raw_dom.get("meta_description"),
        "headings": raw_dom.get("headings") or [],
        "navigation_links": normalized_nav,
        "header_summary": raw_dom.get("header_summary") or {},
        "footer_summary": raw_dom.get("footer_summary") or {},
        "sections": raw_dom.get("sections") or [],
        "forms": raw_dom.get("forms") or [],
        "tables_count": int(raw_dom.get("tables_count") or 0),
        "media": normalized_media,
        "buttons_and_ctas": raw_dom.get("buttons_and_ctas") or [],
        "internal_links": normalized_links,
        "responsive_signals": raw_dom.get("responsive_signals") or {},
    }
