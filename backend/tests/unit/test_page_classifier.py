"""Unit tests for evidence-based page classification."""

import pytest

from app.core.constants import PageType
from app.services.page_classifier_service import PageClassifierService


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("page_data", "expected_type"),
    [
        ({"route_path": "/", "title": "Acme Home"}, PageType.HOME),
        ({"route_path": "/about-us", "title": "About Acme"}, PageType.ABOUT),
        (
            {
                "route_path": "/contact",
                "title": "Contact",
                "forms": [{"action": "/send", "fields": [{"name": "email"}]}],
            },
            PageType.CONTACT,
        ),
        ({"route_path": "/products/widget-pro", "title": "Widget Pro"}, PageType.PRODUCT),
        ({"route_path": "/services/consulting", "title": "Consulting"}, PageType.SERVICE),
        ({"route_path": "/categories/electronics", "title": "Electronics"}, PageType.CATEGORY),
        (
            {
                "route_path": "/blog",
                "title": "Blog",
                "sections": [{"section_type": "blog_list", "item_count": 4}],
            },
            PageType.BLOG_LISTING,
        ),
        ({"route_path": "/blog/launch-post", "title": "Launch Post"}, PageType.BLOG_DETAIL),
        ({"route_path": "/pricing", "title": "Pricing"}, PageType.PRICING),
        ({"route_path": "/portfolio", "title": "Our Work"}, PageType.PORTFOLIO),
        ({"route_path": "/faq", "title": "FAQ"}, PageType.FAQ),
        (
            {"route_path": "/arbitrary-special-route", "title": "Special"},
            PageType.CUSTOM,
        ),
    ],
)
async def test_page_classifier_assigns_evidence_based_types(
    page_data: dict,
    expected_type: PageType,
) -> None:
    classifier = PageClassifierService()
    page_type, confidence, evidence = await classifier.classify_page(page_data)
    assert page_type == expected_type
    assert 0.0 <= confidence <= 1.0
    assert len(evidence) >= 1
