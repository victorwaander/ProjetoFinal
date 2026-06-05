"""Create SQLite indexes for DengueInsight dashboard queries."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import setup_logging
from src.db.indexes import ensure_dashboard_indexes, ensure_reference_indexes


if __name__ == "__main__":
    setup_logging()
    ensure_dashboard_indexes()
    ensure_reference_indexes()
