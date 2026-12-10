"""Where Rewind keeps its data. Override the root with REWIND_HOME."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("REWIND_HOME")
    if override:
        root = Path(override)
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Rewind"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "rewind"
    root.mkdir(parents=True, exist_ok=True)
    return root


def db_path(simulation: bool = False) -> Path:
    return data_dir() / ("simulation.db" if simulation else "rewind.db")


def log_dir() -> Path:
    p = data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def reports_dir() -> Path:
    p = data_dir() / "reports"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return data_dir() / "config.toml"


def lock_path() -> Path:
    return data_dir() / "monitor.lock"
