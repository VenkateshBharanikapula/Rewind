"""User-configurable settings, stored as TOML in the data directory."""
from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from rewind.core.paths import config_path


@dataclass
class Settings:
    light_interval_minutes: int = 10
    full_interval_minutes: int = 45
    event_triggers: bool = True
    event_log_enabled: bool = True
    collector_timeout_seconds: int = 90
    retention_detailed_days: int = 60
    retention_aggregated_days: int = 365
    retention_major_days: int = 1825
    notify_min_severity: str = "HIGH"
    theme: str = "system"  # dark | light | system
    log_level: str = "INFO"
    grouping_window_seconds: int = 300
    notifications: bool = True
    default_my_pc: bool = True
    real_time_monitoring: bool = True
    performance_logs: bool = True
    tooltip_mode: bool = False
    nav_open: str = "history"
    palette: str = "Neo's Noir"
    theme_mode: str = "dark"
    accent: str = "Emerald"
    ui_scale: int = 0
    animations: bool = True
    window_state: str = "normal"
    window_geometry: str = ""

    def validate(self) -> "Settings":
        self.light_interval_minutes = max(1, int(self.light_interval_minutes))
        self.full_interval_minutes = max(5, int(self.full_interval_minutes))
        self.collector_timeout_seconds = max(5, int(self.collector_timeout_seconds))
        self.retention_detailed_days = max(1, int(self.retention_detailed_days))
        self.retention_aggregated_days = max(
            self.retention_detailed_days, int(self.retention_aggregated_days)
        )
        self.retention_major_days = max(
            self.retention_aggregated_days, int(self.retention_major_days)
        )
        if self.theme not in ("dark", "light", "system"):
            self.theme = "system"
        if self.theme_mode not in ("dark", "light", "system"):
            self.theme_mode = "dark"
        if self.accent not in ("Emerald", "Azure", "Violet", "Amber", "Rose"):
            self.accent = "Emerald"
        if self.ui_scale not in (0, 85, 100, 115, 130):
            self.ui_scale = 0
        self.notify_min_severity = self.notify_min_severity.upper() if self.notify_min_severity.upper() in ("MEDIUM", "HIGH", "CRITICAL") else "HIGH"
        self.grouping_window_seconds = max(30, int(self.grouping_window_seconds))
        return self

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or config_path()
        s = cls()
        if path.exists():
            try:
                data = tomllib.loads(path.read_text(encoding="utf-8"))
            except (tomllib.TOMLDecodeError, OSError):
                return s.validate()
            known = {f.name for f in fields(cls)}
            for key, value in data.get("rewind", {}).items():
                if key in known and isinstance(value, type(getattr(s, key))):
                    setattr(s, key, value)
        if s.palette == "Daylight" and "theme_mode" not in (data.get("rewind", {}) if path.exists() else {}):
            s.theme_mode = "light"
        return s.validate()

    def save(self, path: Path | None = None) -> None:
        path = path or config_path()
        lines = ["[rewind]"]
        for key, value in asdict(self).items():
            if isinstance(value, bool):
                lines.append(f"{key} = {'true' if value else 'false'}")
            elif isinstance(value, int):
                lines.append(f"{key} = {value}")
            else:
                lines.append(f'{key} = "{value}"')
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
