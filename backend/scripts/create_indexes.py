"""Ensure all Phase 1 MongoDB Atlas indexes exist."""

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.database.indexes import ensure_phase1_indexes  # noqa: E402
from app.database.mongodb import MongoDBManager  # noqa: E402


async def main() -> None:
    settings = get_settings()
    manager = MongoDBManager()
    db = await manager.connect(settings, initialize_schema=False)
    try:
        indexed = await ensure_phase1_indexes(db)
        for col_name, idx_names in indexed.items():
            print(f"{col_name}: {', '.join(idx_names)}")
    finally:
        await manager.close()


if __name__ == "__main__":
    asyncio.run(main())
