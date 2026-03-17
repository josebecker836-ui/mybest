from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil


DIRECTORIES_TO_COPY = ("app", "config", "docs", "engine", "integrations", "scripts")
FILES_TO_COPY = ("README.md", "pyproject.toml", ".env.example")
OPTIONAL_FILE_COPIES = ((".env", ".env"),)
OPTIONAL_DIRECTORY_COPIES = (
    ("data/market", "data/market"),
    ("data/app", "data/app"),
    ("storage/charts", "storage/charts"),
    ("storage/reports", "storage/reports"),
)


def _copy_file(source: Path, target: Path) -> None:
    if not source.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _copy_tree(source: Path, target: Path) -> None:
    if not source.exists():
        return
    shutil.copytree(source, target, dirs_exist_ok=True)


def main() -> int:
    project_root = Path(__file__).resolve().parents[2]
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bundle_dir = project_root / "deploy-bundles" / f"bundle-{timestamp}"

    (bundle_dir / "data").mkdir(parents=True, exist_ok=True)
    (bundle_dir / "storage").mkdir(parents=True, exist_ok=True)

    for directory_name in DIRECTORIES_TO_COPY:
        _copy_tree(project_root / directory_name, bundle_dir / directory_name)

    for file_name in FILES_TO_COPY:
        _copy_file(project_root / file_name, bundle_dir / file_name)

    for source_name, target_name in OPTIONAL_FILE_COPIES:
        _copy_file(project_root / source_name, bundle_dir / target_name)

    for source_name, target_name in OPTIONAL_DIRECTORY_COPIES:
        _copy_tree(project_root / source_name, bundle_dir / target_name)

    print(f"已导出部署包：{bundle_dir}")
    print("建议迁移时至少保留 .env、data/market、data/app 和 storage 目录。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
