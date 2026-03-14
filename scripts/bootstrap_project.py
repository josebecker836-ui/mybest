from __future__ import annotations

from pathlib import Path


def bootstrap_project(project_root: str | Path) -> Path:
    root = Path(project_root)
    required_dirs = [
        root / "data" / "market",
        root / "data" / "app",
        root / "storage" / "charts",
        root / "storage" / "reports",
        root / "scripts",
    ]
    for path in required_dirs:
        path.mkdir(parents=True, exist_ok=True)
    return root


if __name__ == "__main__":
    bootstrap_project(Path(__file__).resolve().parents[1])
