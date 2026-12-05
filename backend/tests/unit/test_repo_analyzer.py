"""Unit tests for read-only GitHub repository inspection (frontend & backend)."""

import base64
import json

import httpx
import pytest

from app.core.config import Settings
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.services.github_service import GitHubService
from app.services.repo_analyzer_service import RepoAnalyzerService
from app.tools.github.repo_reader import is_safe_inspectable_path


def _b64(text: str) -> dict:
    return {
        "encoding": "base64",
        "size": len(text.encode("utf-8")),
        "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
    }


def test_repo_path_safety_filters_secrets_and_binaries() -> None:
    assert is_safe_inspectable_path("src/components/Hero.tsx", 1200) is True
    assert is_safe_inspectable_path(".env.example", 300) is True
    assert is_safe_inspectable_path(".env", 300) is False
    assert is_safe_inspectable_path(".env.production", 300) is False
    assert is_safe_inspectable_path("keys/private.pem", 300) is False
    assert is_safe_inspectable_path("node_modules/react/index.js", 300) is False
    assert is_safe_inspectable_path("public/banner.png", 300) is False


@pytest.mark.asyncio
async def test_frontend_and_backend_repo_analysis(
    mongo_env: tuple[MongoDBManager, object],
    test_settings: Settings,
) -> None:
    db_manager, _ = mongo_env
    analysis_repo = AnalysisRepository(db_manager)

    fe_files = {
        "package.json": json.dumps(
            {
                "dependencies": {"next": "15.1.0", "react": "19.0.0", "tailwindcss": "^3.4.0"},
                "devDependencies": {"typescript": "^5.7.0"},
                "scripts": {"build": "next build"},
            }
        ),
        "tsconfig.json": "{}",
        "tailwind.config.ts": 'export default { theme: { extend: { colors: { brand: "#4338CA" } } } };',
        "src/app/layout.tsx": "export default function RootLayout() { return null; }",
        "src/app/page.tsx": "export default function HomePage() { return null; }",
        "src/components/HeroBanner.tsx": (
            "interface HeroBannerProps {\n"
            "  title: string;\n"
            "  ctaHref?: string;\n"
            "}\n"
            "export function HeroBanner(props: HeroBannerProps) { return null; }\n"
        ),
        "public/logo.svg": "<svg />",
    }
    be_files = {
        "requirements.txt": "fastapi>=0.115.0\npymongo>=4.10.0\nPyJWT>=2.9.0\n",
        ".env.example": "MONGODB_URI=\nJWT_SECRET=\n",
        "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
        "app/routes/posts.py": (
            "from pydantic import BaseModel\n"
            "class BlogPost(BaseModel):\n"
            "    title: str\n"
            '@router.get("/posts")\n'
            "def list_posts():\n"
            '    role = "editor"\n'
            "    return []\n"
        ),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/repos/acme/web/git/trees/main":
            return httpx.Response(
                200,
                json={"tree": [{"path": p, "size": len(c), "type": "blob"} for p, c in fe_files.items()]},
            )
        if path.startswith("/repos/acme/web/contents/"):
            rel = path.split("/repos/acme/web/contents/", 1)[1]
            if rel in fe_files:
                return httpx.Response(200, json=_b64(fe_files[rel]))
        if path == "/repos/acme/api/git/trees/main":
            return httpx.Response(
                200,
                json={"tree": [{"path": p, "size": len(c), "type": "blob"} for p, c in be_files.items()]},
            )
        if path.startswith("/repos/acme/api/contents/"):
            rel = path.split("/repos/acme/api/contents/", 1)[1]
            if rel in be_files:
                return httpx.Response(200, json=_b64(be_files[rel]))
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gh = GitHubService(settings=test_settings, http_client=client)
        analyzer = RepoAnalyzerService(
            github_service=gh,
            analysis_repo=analysis_repo,
            settings=test_settings,
        )

        fe_result = await analyzer.analyze_repository(
            analysis_id="ana_repo_1",
            project_id="proj_1",
            organization_id="org_1",
            role="frontend",
            repository_url="https://github.com/acme/web",
        )
        assert fe_result["framework"] == "Next.js"
        assert fe_result["language"] == "TypeScript"
        assert fe_result["routing_architecture"] == "Next.js App Router"
        assert fe_result["styling_system"] == "Tailwind CSS"
        assert fe_result["reusable_components"][0]["name"] == "HeroBanner"
        assert len(fe_result["reusable_components"][0]["props"]) == 2

        be_result = await analyzer.analyze_repository(
            analysis_id="ana_repo_1",
            project_id="proj_1",
            organization_id="org_1",
            role="backend",
            repository_url="https://github.com/acme/api",
        )
        assert be_result["language"] == "Python"
        assert be_result["framework"] == "FastAPI"
        assert be_result["database_technology"] == "MongoDB"
        assert any(ep["path"] == "/posts" for ep in be_result["discovered_endpoints"])
        assert any(dm["name"] == "BlogPost" for dm in be_result["data_models"])
        assert "editor" in be_result["user_roles"]
        assert "MONGODB_URI" in be_result["env_variables_detected"]
