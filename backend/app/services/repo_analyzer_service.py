"""Evidence-based, read-only GitHub repository analyzer for frontend and backend repos."""

import json
import re
import uuid
from typing import Any

from app.core.config import Settings, get_settings
from app.database.repositories.analysis_repository import AnalysisRepository
from app.services.github_service import GitHubService
from app.tools.github.repo_reader import prioritize_inspection_paths

TS_PROPS_RE = re.compile(
    r"(?:interface|type)\s+([A-Za-z0-9_]+Props)\s*(?:=\s*)?\{([^}]{0,1200})\}",
    re.MULTILINE,
)
PY_ROUTE_RE = re.compile(
    r"@(?:router|app)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)
EXPRESS_ROUTE_RE = re.compile(
    r"(?:router|app)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)
PY_MODEL_RE = re.compile(
    r"class\s+([A-Za-z0-9_]+)\((?:BaseModel|Document|Model)[^)]*\):",
)
ENV_KEY_RE = re.compile(r"^([A-Z][A-Z0-9_]{2,})=", re.MULTILINE)


class RepoAnalyzerService:
    """Inspects GitHub frontend and backend repositories via bounded read-only API calls."""

    def __init__(
        self,
        *,
        github_service: GitHubService,
        analysis_repo: AnalysisRepository,
        settings: Settings | None = None,
    ) -> None:
        self._github = github_service
        self._repo = analysis_repo
        self._settings = settings or get_settings()

    async def analyze_repository(
        self,
        *,
        analysis_id: str,
        project_id: str,
        organization_id: str,
        role: str,
        repository_url: str,
        default_branch: str = "main",
        encrypted_access_reference: str | None = None,
    ) -> dict[str, Any]:
        """Inspect a GitHub repository read-only and persist verifiable findings."""
        tree_res = await self._github.get_repository_tree(
            repository_url=repository_url,
            branch=default_branch,
            encrypted_access_reference=encrypted_access_reference,
        )
        if not tree_res.get("ok") and tree_res.get("status_code") == 404 and default_branch == "main":
            fallback_res = await self._github.get_repository_tree(
                repository_url=repository_url,
                branch="master",
                encrypted_access_reference=encrypted_access_reference,
            )
            if fallback_res.get("ok"):
                tree_res = fallback_res
                default_branch = "master"
        tree = tree_res.get("tree") or []
        warnings: list[str] = []
        if not tree_res.get("ok"):
            warnings.append(
                f"Repository tree retrieval incomplete ({tree_res.get('status_code') or tree_res.get('error', 'offline')})."
            )

        selected_paths = prioritize_inspection_paths(
            tree,
            max_files=min(self._settings.repo_max_files, 45),
        )
        file_contents: dict[str, str] = {}
        for path in selected_paths:
            content = await self._github.get_file_content(
                repository_url=repository_url,
                file_path=path,
                branch=default_branch,
                encrypted_access_reference=encrypted_access_reference,
            )
            if content is not None:
                file_contents[path] = content

        if role == "frontend":
            findings = self._extract_frontend_findings(tree, file_contents)
        else:
            findings = self._extract_backend_findings(tree, file_contents)

        doc = {
            "repo_analysis_id": f"repo_{uuid.uuid4().hex[:12]}",
            "analysis_id": analysis_id,
            "project_id": project_id,
            "organization_id": organization_id,
            "role": role,
            "repository_url": repository_url,
            "default_branch": default_branch,
            "files_inspected_count": len(file_contents),
            "evidence_paths": sorted(file_contents.keys()),
            "warnings": warnings,
            **findings,
        }
        return await self._repo.upsert_repo_analysis(doc)

    def _extract_frontend_findings(
        self,
        tree: list[dict[str, Any]],
        files: dict[str, str],
    ) -> dict[str, Any]:
        all_paths = [str(item.get("path") or "") for item in tree]
        pkg_json = self._parse_json_safe(files.get("package.json"))

        deps = {
            **(pkg_json.get("dependencies") or {}),
            **(pkg_json.get("devDependencies") or {}),
        }

        framework = None
        framework_version = None
        for candidate, label in (
            ("next", "Next.js"),
            ("nuxt", "Nuxt"),
            ("astro", "Astro"),
            ("@sveltejs/kit", "SvelteKit"),
            ("react", "React"),
            ("vue", "Vue"),
        ):
            if candidate in deps:
                framework = label
                framework_version = str(deps[candidate])
                break

        has_ts = "typescript" in deps or "tsconfig.json" in files or any(
            p.endswith((".ts", ".tsx")) for p in all_paths
        )
        language = "TypeScript" if has_ts else ("JavaScript" if pkg_json else None)

        routing_arch = None
        if any("/app/" in p or p.startswith("app/") for p in all_paths) and framework == "Next.js":
            routing_arch = "Next.js App Router"
        elif any("/pages/" in p or p.startswith("pages/") for p in all_paths) and framework == "Next.js":
            routing_arch = "Next.js Pages Router"
        elif "react-router-dom" in deps:
            routing_arch = "React Router"

        entry_points = [
            p
            for p in all_paths
            if p.endswith(("app/layout.tsx", "app/layout.jsx", "pages/_app.tsx", "src/main.tsx", "index.html"))
        ][:10]
        page_components = [
            p
            for p in all_paths
            if p.endswith(("page.tsx", "page.jsx")) or ("/pages/" in p and p.endswith((".tsx", ".jsx", ".js")))
        ][:40]

        reusable_components: list[dict[str, Any]] = []
        for path, content in files.items():
            if "/components/" not in path and not path.startswith("components/"):
                continue
            comp_name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            props_list: list[dict[str, Any]] = []
            for match in TS_PROPS_RE.finditer(content):
                raw_fields = [
                    line.strip().rstrip(";")
                    for line in match.group(2).splitlines()
                    if ":" in line and not line.strip().startswith("//")
                ]
                for field_line in raw_fields[:15]:
                    pname, ptype = [part.strip() for part in field_line.split(":", 1)]
                    props_list.append({"name": pname.rstrip("?"), "type": ptype, "optional": "?" in pname})
            reusable_components.append(
                {
                    "name": comp_name,
                    "source_path": path,
                    "props": props_list,
                }
            )

        styling_system = "Tailwind CSS" if "tailwindcss" in deps else (
            "CSS Modules / Global CSS" if any(p.endswith(".css") for p in all_paths) else None
        )
        design_tokens: dict[str, Any] = {}
        for path, content in files.items():
            if "tailwind.config" in path:
                design_tokens["tailwind_config_path"] = path
                colors = re.findall(r"#[0-9a-fA-F]{3,8}", content)
                if colors:
                    design_tokens["hex_palette"] = sorted(set(colors))[:20]

        cms_integrations = [
            cms_name
            for pkg, cms_name in (
                ("@measured/puck", "Puck"),
                ("payload", "Payload CMS"),
                ("@sanity/client", "Sanity"),
                ("contentful", "Contentful"),
                ("@strapi/strapi", "Strapi"),
            )
            if pkg in deps
        ]

        auth_providers = [
            name
            for pkg, name in (
                ("next-auth", "NextAuth"),
                ("@auth0/nextjs-auth0", "Auth0"),
                ("@clerk/nextjs", "Clerk"),
            )
            if pkg in deps
        ]

        asset_dirs = sorted(
            {
                p.split("/", 1)[0]
                for p in all_paths
                if p.startswith(("public/", "assets/", "src/assets/"))
            }
        )
        api_services = [
            p for p in all_paths if any(seg in p.lower() for seg in ("/services/", "/api/", "api-client"))
        ][:20]

        env_vars = self._extract_env_names(files)
        build_config = {
            "scripts": pkg_json.get("scripts") or {},
            "config_files": [p for p in all_paths if p.startswith(("next.config", "vercel.json", "netlify.toml"))],
        }

        return {
            "language": language,
            "framework": framework,
            "framework_version": framework_version,
            "entry_points": entry_points,
            "routing_architecture": routing_arch,
            "page_components": page_components,
            "reusable_components": reusable_components,
            "styling_system": styling_system,
            "design_tokens": design_tokens,
            "content_sources": [p for p in all_paths if p.endswith((".mdx", ".md", ".json")) and "package" not in p][:20],
            "api_services": api_services,
            "auth_implementation": {"providers": auth_providers},
            "existing_cms_integrations": cms_integrations,
            "asset_directories": asset_dirs,
            "build_configuration": build_config,
            "env_variables_detected": env_vars,
        }

    def _extract_backend_findings(
        self,
        tree: list[dict[str, Any]],
        files: dict[str, str],
    ) -> dict[str, Any]:
        all_paths = [str(item.get("path") or "") for item in tree]
        req_txt = files.get("requirements.txt", "").lower()
        pyproject = files.get("pyproject.toml", "").lower()
        pkg_json = self._parse_json_safe(files.get("package.json"))
        node_deps = {
            **(pkg_json.get("dependencies") or {}),
            **(pkg_json.get("devDependencies") or {}),
        }

        language = None
        framework = None
        if req_txt or pyproject or any(p.endswith(".py") for p in all_paths):
            language = "Python"
            combined = f"{req_txt}\n{pyproject}"
            for pkg, label in (("fastapi", "FastAPI"), ("django", "Django"), ("flask", "Flask")):
                if pkg in combined:
                    framework = label
                    break
        elif pkg_json or any(p.endswith((".ts", ".js")) for p in all_paths):
            language = "TypeScript" if "typescript" in node_deps else "JavaScript"
            for pkg, label in (("@nestjs/core", "NestJS"), ("express", "Express"), ("fastify", "Fastify")):
                if pkg in node_deps:
                    framework = label
                    break

        discovered_endpoints: list[dict[str, Any]] = []
        data_models: list[dict[str, Any]] = []
        roles: set[str] = set()

        for path, content in files.items():
            for match in PY_ROUTE_RE.finditer(content):
                discovered_endpoints.append(
                    {
                        "method": match.group(1).upper(),
                        "path": match.group(2),
                        "source_file": path,
                    }
                )
            for match in EXPRESS_ROUTE_RE.finditer(content):
                discovered_endpoints.append(
                    {
                        "method": match.group(1).upper(),
                        "path": match.group(2),
                        "source_file": path,
                    }
                )
            for match in PY_MODEL_RE.finditer(content):
                data_models.append(
                    {
                        "name": match.group(1),
                        "source_file": path,
                    }
                )
            for role_candidate in ("owner", "admin", "editor", "member", "viewer"):
                if f'"{role_candidate}"' in content.lower() or f"'{role_candidate}'" in content.lower():
                    roles.add(role_candidate)

        db_tech = None
        py_and_node = f"{req_txt}\n{pyproject}\n{' '.join(node_deps.keys())}".lower()
        for marker, label in (
            ("pymongo", "MongoDB"),
            ("mongodb", "MongoDB"),
            ("mongoose", "MongoDB"),
            ("motor", "MongoDB"),
            ("prisma", "Prisma"),
        ):
            if marker in py_and_node:
                db_tech = label
                break

        storage = [
            label
            for marker, label in (("hostinger", "Hostinger CDN"), ("cloudinary", "Cloudinary"), ("boto3", "S3"))
            if marker in py_and_node
        ]

        auth_impl = {
            "jwt_detected": "jwt" in py_and_node or "pyjwt" in py_and_node or "jsonwebtoken" in py_and_node,
            "oauth_detected": "oauth" in py_and_node or "authlib" in py_and_node,
        }

        return {
            "language": language,
            "framework": framework,
            "entry_points": [p for p in all_paths if p.endswith(("main.py", "run.py", "server.ts", "index.ts"))][:10],
            "discovered_endpoints": discovered_endpoints[:80],
            "data_models": data_models[:60],
            "database_technology": db_tech,
            "auth_implementation": auth_impl,
            "user_roles": sorted(roles),
            "storage_integrations": storage,
            "env_variables_detected": self._extract_env_names(files),
        }

    @staticmethod
    def _parse_json_safe(raw: str | None) -> dict[str, Any]:
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def _extract_env_names(files: dict[str, str]) -> list[str]:
        names: set[str] = set()
        for path, content in files.items():
            if path.endswith(".env.example"):
                for match in ENV_KEY_RE.finditer(content):
                    names.add(match.group(1))
        return sorted(names)
