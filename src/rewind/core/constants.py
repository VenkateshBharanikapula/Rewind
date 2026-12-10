"""Shared constants: versions, severity levels, labels."""
from __future__ import annotations

from enum import IntEnum

APP_NAME = "Rewind"
APP_VERSION = "0.5.0"
TAGLINE = "Remember what changed."
SCHEMA_VERSION = 2
ANALYSIS_VERSION = 1


class Severity(IntEnum):
    INFO = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    @classmethod
    def from_name(cls, name: str) -> "Severity":
        try:
            return cls[name.strip().upper()]
        except KeyError as exc:
            raise ValueError(f"unknown severity: {name!r}") from exc

    @property
    def icon(self) -> str:
        return SEVERITY_ICONS[self]


# Icons + text labels are always shown together; colour is never the only signal.
SEVERITY_ICONS = {
    Severity.INFO: "i",
    Severity.LOW: "v",
    Severity.MEDIUM: "◆",
    Severity.HIGH: "▲",
    Severity.CRITICAL: "■",
}

ENTITY_LABELS = {
    "os": "Operating system",
    "hardware": "Hardware",
    "application": "Applications",
    "service": "Services",
    "startup": "Startup entries",
    "driver": "Drivers",
    "scheduled_task": "Scheduled tasks",
    "network_adapter": "Network adapters",
    "network_config": "Network configuration",
    "environment": "Environment variables",
    "security": "Security configuration",
    "storage_volume": "Storage volumes",
}

ENTITY_SINGULAR = {
    "os": "operating system setting",
    "hardware": "hardware item",
    "application": "application",
    "service": "service",
    "startup": "startup entry",
    "driver": "driver",
    "scheduled_task": "scheduled task",
    "network_adapter": "network adapter",
    "network_config": "network configuration",
    "environment": "environment variable",
    "security": "security setting",
    "storage_volume": "storage volume",
}

CORRELATION_DISCLAIMER = (
    "Scores indicate how strongly a change lines up with the reported problem "
    "(timing, category, size and persistence). They show correlation strength, "
    "not the probability that the change caused the problem."
)
