"""Direct host runner for the LGPSM Agentic CMS backend (no Docker)."""

import uvicorn

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.app_env == "development",
    )


if __name__ == "__main__":
    main()
