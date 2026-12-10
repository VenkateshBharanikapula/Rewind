"""Operating system and basic hardware identity."""
from __future__ import annotations

import platform
import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.windows.registry import RegistryReader, read_values_safe

CURRENT_VERSION = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
CPU0 = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"


class OsCollector(Collector):
    name = "os"
    version = "1"
    tier = "full"
    entity_types = ("os", "hardware")
    source = "registry"

    def __init__(self, reader: RegistryReader | None = None):
        self.reader = reader

    def available(self):
        if self.reader is None and sys.platform != "win32":
            return False, "Windows only"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        r = self.new_result()
        reader = self.reader or _default_reader()
        cv = read_values_safe(reader, "HKLM", CURRENT_VERSION) or {}
        if not cv:
            r.warnings.append("CurrentVersion key not readable")
        build = str(cv.get("CurrentBuild", platform.version()))
        # Windows 11 still reports 'Windows 10' in ProductName; build >= 22000 is Windows 11
        product = str(cv.get("ProductName", "Windows"))
        if build.isdigit() and int(build) >= 22000:
            product = product.replace("Windows 10", "Windows 11")
        r.items.append(Item("os", "windows", product, {
            "product_name": product,
            "display_version": str(cv.get("DisplayVersion", cv.get("ReleaseId", ""))),
            "build": build,
            "ubr": int(cv.get("UBR", 0) or 0),
            "edition": str(cv.get("EditionID", "")),
            "architecture": platform.machine(),
        }))
        cpu = read_values_safe(reader, "HKLM", CPU0) or {}
        ram_gb = None
        try:
            import psutil

            ram_gb = round(psutil.virtual_memory().total / 2**30)
            cores = psutil.cpu_count(logical=False) or psutil.cpu_count()
        except Exception:
            cores = None
            r.warnings.append("psutil unavailable; RAM/core count missing")
        r.items.append(Item("hardware", "system", "System hardware", {
            "cpu": " ".join(str(cpu.get("ProcessorNameString", "")).split()),
            "cpu_cores": cores,
            "ram_gb": ram_gb,
        }))
        return r


def _default_reader() -> RegistryReader:
    from rewind.windows.registry import WinRegistry

    return WinRegistry()
