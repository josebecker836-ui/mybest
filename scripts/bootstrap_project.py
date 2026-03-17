from __future__ import annotations

import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.init_db import init_db


DEFAULT_UPDATE_SCRIPT_SOURCE = Path(r"D:/APP/D/update_data_60days.py")
DEFAULT_MARKET_DB_SOURCE = Path(r"D:/APP/D/local_stock_data.db")
DEFAULT_MARKET_CONFIG_SOURCE = Path(r"D:/APP/D/config.json")


def bootstrap_project(
    project_root: str | Path,
    update_script_source: str | Path = DEFAULT_UPDATE_SCRIPT_SOURCE,
    market_db_source: str | Path = DEFAULT_MARKET_DB_SOURCE,
    market_config_source: str | Path | None = DEFAULT_MARKET_CONFIG_SOURCE,
) -> Path:
    root = Path(project_root)
    required_dirs = [
        root / "data" / "market",
        root / "data" / "app",
        root / "storage" / "charts",
        root / "storage" / "reports",
        root / "scripts",
        root / "integrations" / "market_data",
    ]
    for path in required_dirs:
        path.mkdir(parents=True, exist_ok=True)

    update_script_source = Path(update_script_source)
    market_db_source = Path(market_db_source)
    market_config_source = Path(market_config_source) if market_config_source else None

    copied_script = root / "integrations" / "market_data" / "copied_update_data.py"
    copied_db = root / "data" / "market" / "local_stock_data.db"
    copied_config = root / "data" / "market" / "config.json"
    app_db = root / "data" / "app" / "app_state.db"

    shutil.copy2(update_script_source, copied_script)
    shutil.copy2(market_db_source, copied_db)
    if market_config_source and market_config_source.exists():
        shutil.copy2(market_config_source, copied_config)
    init_db(app_db)
    return root


if __name__ == "__main__":
    bootstrap_project(PROJECT_ROOT)
