"""Evidence-based page type classification combining deterministic signals and optional LLM."""

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.constants import PageType
from app.core.logging import get_logger
from app.core.security import sanitize_for_llm
from app.prompts.page_classification import build_page_classification_prompt
from app.prompts.system_prompts import ORCHESTRATOR_SYSTEM_PROMPT
from app.services.llm_service import LLMService

logger = get_logger(__name__)


class PageClassifierService:
    """Classifies crawled pages using deterministic evidence first and LLM only when ambiguous."""

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self._llm = llm_service or LLMService()

    def classify_deterministic(self, page_data: dict[str, Any]) -> tuple[PageType, float, list[str]]:
        """Score page evidence across supported PageType categories."""
        route_path = str(page_data.get("route_path") or "/").lower().strip()
        title = str(page_data.get("title") or "").lower()
        headings = [str(h.get("text") or "").lower() for h in (page_data.get("headings") or [])]
        heading_blob = " ".join(headings)
        sections = page_data.get("sections") or []
        section_types = {str(s.get("section_type") or "") for s in sections}
        forms = page_data.get("forms") or []
        text_corpus = f"{route_path} {title} {heading_blob}".strip()

        evidence: list[str] = []

        if route_path in ("", "/", "/index", "/index.html", "/home"):
            evidence.append(f"Root route path '{route_path or '/'}'")
            return PageType.HOME, 0.96, evidence

        if any(tok in route_path for tok in ("/contact", "/get-in-touch", "/support")):
            evidence.append(f"Route path matches contact pattern: {route_path}")
            if forms:
                evidence.append(f"Detected {len(forms)} form(s) on page")
                return PageType.CONTACT, 0.94, evidence
            return PageType.CONTACT, 0.85, evidence

        if any(tok in route_path for tok in ("/about", "/team", "/company", "/our-story")):
            evidence.append(f"Route path matches about pattern: {route_path}")
            return PageType.ABOUT, 0.9, evidence

        if any(tok in route_path for tok in ("/pricing", "/plans")):
            evidence.append(f"Route path matches pricing pattern: {route_path}")
            return PageType.PRICING, 0.92, evidence

        if any(tok in route_path for tok in ("/faq", "/help", "/questions")):
            evidence.append(f"Route path matches FAQ pattern: {route_path}")
            return PageType.FAQ, 0.9, evidence

        if any(tok in route_path for tok in ("/portfolio", "/case-studies", "/work", "/projects")):
            evidence.append(f"Route path matches portfolio pattern: {route_path}")
            return PageType.PORTFOLIO, 0.86, evidence

        if any(tok in route_path for tok in ("/category", "/categories", "/collections")):
            evidence.append(f"Route path matches category pattern: {route_path}")
            return PageType.CATEGORY, 0.85, evidence

        if route_path in ("/blog", "/articles", "/news", "/insights") or (
            any(tok in route_path for tok in ("/blog", "/articles", "/news"))
            and "blog_list" in section_types
        ):
            evidence.append(f"Route/section indicates blog listing: {route_path}")
            return PageType.BLOG_LISTING, 0.88, evidence

        if any(tok in route_path for tok in ("/blog/", "/articles/", "/news/", "/posts/")):
            evidence.append(f"Nested article route indicates blog detail: {route_path}")
            return PageType.BLOG_DETAIL, 0.86, evidence

        if any(tok in route_path for tok in ("/product/", "/products/", "/shop/", "/item/")):
            evidence.append(f"Route matches product detail pattern: {route_path}")
            return PageType.PRODUCT, 0.88, evidence

        if any(tok in route_path for tok in ("/service", "/services", "/solutions")):
            evidence.append(f"Route matches service pattern: {route_path}")
            return PageType.SERVICE, 0.85, evidence

        # Secondary content/heading signals (lower confidence)
        if "pricing" in heading_blob or "pricing_grid" in section_types:
            evidence.append("Pricing heading or pricing grid section detected")
            return PageType.PRICING, 0.78, evidence

        if forms and ("contact" in text_corpus or "message" in text_corpus):
            evidence.append("Contact keywords + form detected")
            return PageType.CONTACT, 0.8, evidence

        if "hero" in section_types and len(sections) >= 2 and page_data.get("buttons_and_ctas"):
            evidence.append("Hero section with multiple blocks and CTAs")
            return PageType.LANDING, 0.65, evidence

        evidence.append("No strong category signal; defaulting to custom")
        return PageType.CUSTOM, 0.5, evidence

    async def classify_page(
        self,
        page_data: dict[str, Any],
    ) -> tuple[PageType, float, list[str]]:
        """Classify page with deterministic rules, escalating only ambiguous cases to LLM."""
        page_type, confidence, evidence = self.classify_deterministic(page_data)
        if confidence >= 0.75:
            return page_type, confidence, evidence

        model = self._llm.get_chat_model()
        if model is None:
            if confidence < 0.55:
                return PageType.CUSTOM, confidence, evidence
            return page_type, confidence, evidence

        compact_payload = sanitize_for_llm(
            {
                "route_path": page_data.get("route_path"),
                "title": page_data.get("title"),
                "meta_description": page_data.get("meta_description"),
                "headings": (page_data.get("headings") or [])[:12],
                "section_types": [s.get("section_type") for s in (page_data.get("sections") or [])],
                "forms_count": len(page_data.get("forms") or []),
                "ctas": (page_data.get("buttons_and_ctas") or [])[:10],
            }
        )
        outcome = await self._llm.invoke_with_retry(
            [
                SystemMessage(content=ORCHESTRATOR_SYSTEM_PROMPT),
                HumanMessage(content=build_page_classification_prompt(compact_payload)),
            ],
            operation_name="classify_page",
        )
        if outcome.success and outcome.content:
            try:
                parsed = json.loads(outcome.content)
                candidate_raw = str(parsed.get("page_type", "custom")).lower().strip()
                llm_conf = float(parsed.get("confidence", 0.5))
                llm_evidence = [str(e) for e in (parsed.get("evidence") or [])][:5]

                if candidate_raw in {pt.value for pt in PageType} and llm_conf >= 0.6:
                    return PageType(candidate_raw), min(1.0, max(0.0, llm_conf)), [*evidence, *llm_evidence]
            except Exception as exc:
                logger.warning(
                    "LLM page classification parse failed; retaining deterministic result",
                    extra={"extra_fields": {"route_path": page_data.get("route_path"), "error": str(exc)}},
                )
        elif outcome.degraded and outcome.warning:
            evidence = [*evidence, outcome.warning]

        return (PageType.CUSTOM, confidence, evidence) if confidence < 0.55 else (page_type, confidence, evidence)
