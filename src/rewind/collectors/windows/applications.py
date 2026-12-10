"""Installed applications from the Uninstall registry keys (source=registry, confidence=high)."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import clean_str, parse_install_date
from rewind.windows.registry import RegistryKeyNotFound, RegistryReader

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
WOW_UNINSTALL = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
SOURCES = (("HKLM", UNINSTALL, "machine"), ("HKLM", WOW_UNINSTALL, "machine-x86"), ("HKCU", UNINSTALL, "user"))
_SKIP_RELEASE = {"update", "hotfix", "security update", "update rollup", "service pack"}


def build_application(scope: str, subkey: str, values: dict) -> Item | None:
    name = clean_str(values.get("DisplayName"))
    if not name:
        return None
    if values.get("SystemComponent") == 1 or values.get("ParentKeyName"):
        return None
    if clean_str(values.get("ReleaseType")).lower() in _SKIP_RELEASE:
        return None
    return Item("application", f"{scope}:{subkey}", name, {
        "name": name,
        "publisher": clean_str(values.get("Publisher")),
        "version": clean_str(values.get("DisplayVersion")),
        "install_date": parse_install_date(values.get("InstallDate")),
        "install_location": clean_str(values.get("InstallLocation")),
        "scope": scope,
        "source": "registry",
        "confidence": "high",
    })


class ApplicationsCollector(Collector):
    name = "applications"
    version = "1"
    tier = "full"
    entity_types = ("application",)
    source = "registry"

    def __init__(self, reader: RegistryReader | None = None):
        self.reader = reader

    def available(self):
        if self.reader is None and sys.platform != "win32":
            return False, "Windows only"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        from rewind.collectors.windows.os_hw import _default_reader

        r = self.new_result()
        reader = self.reader or _default_reader()
        readable = 0
        seen: set[str] = set()
        for hive, path, scope in SOURCES:
            ctx.check_cancelled()
            try:
                subkeys = reader.subkeys(hive, path)
            except RegistryKeyNotFound:
                continue
            except PermissionError:
                r.warnings.append(f"{hive}\\{path}: access denied")
                r.status = "partial"
                continue
            readable += 1
            for sub in subkeys:
                try:
                    vals = reader.values(hive, f"{path}\\{sub}")
                except (RegistryKeyNotFound, PermissionError, OSError):
                    r.warnings.append(f"{scope}:{sub}: disappeared or unreadable")  # uninstall race
                    continue
                item = build_application(scope, sub, vals)
                if item and item.natural_key not in seen:
                    seen.add(item.natural_key)
                    r.items.append(item)
        if readable == 0:
            r.status = "failed"
            r.errors.append(__import__("rewind.domain.models", fromlist=["CollectorError"]).CollectorError(
                "NO_SOURCE", "No uninstall registry location was readable"))
        return r
