from __future__ import annotations

from pathlib import Path


def test_bootstrap_creates_expected_directories(tmp_path: Path):
    from scripts.bootstrap_project import bootstrap_project

    project_root = tmp_path / "a_share_daily_recommendation_web"
    bootstrap_project(project_root=project_root)

    assert (project_root / "data" / "market").exists()
    assert (project_root / "data" / "app").exists()
    assert (project_root / "storage" / "charts").exists()
    assert (project_root / "scripts").exists()
