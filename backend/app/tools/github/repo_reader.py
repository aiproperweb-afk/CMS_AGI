"""Safe read-only GitHub repository path filtering and prioritization helpers."""

IGNORED_DIRS: tuple[str, ...] = (
    "node_modules/",
    ".next/",
    ".git/",
    "dist/",
    "build/",
    "out/",
    ".venv/",
    "venv/",
    "__pycache__/",
    "coverage/",
    ".pytest_cache/",
)

IGNORED_BINARY_EXTENSIONS: tuple[str, ...] = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".mp4",
    ".mp3",
    ".lock",
)

SECRET_FILENAMES: frozenset[str] = frozenset(
    {
        ".env",
        ".env.local",
        ".env.production",
        ".env.development",
        "id_rsa",
        "id_ed25519",
        "credentials.json",
    }
)


def is_safe_inspectable_path(path: str, size_bytes: int, max_file_bytes: int = 100_000) -> bool:
    """Return True if a repository blob path is safe, text-based, and within size limits."""
    if size_bytes > max_file_bytes:
        return False
    lower = path.lower().lstrip("/")
    if any(lower.startswith(prefix) or f"/{prefix}" in lower for prefix in IGNORED_DIRS):
        return False
    filename = lower.rsplit("/", 1)[-1]
    if filename in SECRET_FILENAMES or (filename.startswith(".env.") and filename != ".env.example"):
        return False
    if filename.endswith((".pem", ".key", ".p12", ".pfx")):
        return False
    if lower.endswith(IGNORED_BINARY_EXTENSIONS) or filename in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml"):
        return False
    return True


def prioritize_inspection_paths(tree_entries: list[dict], max_files: int = 200) -> list[str]:
    """Order repository files so manifests, configs, routes, components, and models come first."""
    high_priority: list[str] = []
    medium_priority: list[str] = []
    other_paths: list[str] = []

    manifest_names = {
        "package.json",
        "tsconfig.json",
        "next.config.mjs",
        "next.config.ts",
        "next.config.js",
        "tailwind.config.ts",
        "tailwind.config.js",
        "requirements.txt",
        "pyproject.toml",
        ".env.example",
        "prisma/schema.prisma",
    }

    for entry in tree_entries:
        path = str(entry.get("path") or "")
        size = int(entry.get("size") or 0)
        if not path or not is_safe_inspectable_path(path, size):
            continue
        lower = path.lower()
        name = lower.rsplit("/", 1)[-1]
        if name in manifest_names or lower in manifest_names or "globals.css" in lower:
            high_priority.append(path)
        elif any(
            marker in lower
            for marker in (
                "/app/",
                "/pages/",
                "/components/",
                "/services/",
                "/routes/",
                "/routers/",
                "/api/",
                "/models/",
                "/schemas/",
                "main.py",
                "app.py",
                "server.",
            )
        ):
            medium_priority.append(path)
        else:
            other_paths.append(path)

    return (high_priority + medium_priority + other_paths)[:max_files]
