"""Friendly root entrypoint for DengueInsight.

Run from repository root:
    python main.py
"""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    """Start the desktop launcher from project/launcher.py."""
    root_dir = Path(__file__).resolve().parent
    project_dir = root_dir / "project"

    if not project_dir.exists():
        raise FileNotFoundError(f"Diretorio nao encontrado: {project_dir}")

    project_path = str(project_dir)
    if project_path not in sys.path:
        sys.path.insert(0, project_path)

    from launcher import main as launcher_main

    launcher_main()


if __name__ == "__main__":
    main()
