"""Windows services (configuration only; running state is volatile and deliberately not stored)."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import clean_str, extract_executable, normalize_start_type


def build_service(info: dict) -> Item | None:
    name = clean_str(info.get("name"))
    if not name:
        return None
    binpath = clean_str(info.get("binpath"))
    display = clean_str(info.get("display_name")) or name
    return Item("service", name, display, {
        "name": name,
        "display_name": display,
        "start_type": normalize_start_type(info.get("start_type", "")),
        "executable": extract_executable(binpath),
        "command": binpath,
        "run_as": clean_str(info.get("username")),
    })


class ServicesCollector(Collector):
    name = "services"
    version = "1"
    tier = "full"
    entity_types = ("service",)
    source = "service-control-manager"

    def available(self):
        if sys.platform != "win32":
            return False, "Windows only"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        import psutil

        r = self.new_result()
        skipped = 0
        for svc in psutil.win_service_iter():
            ctx.check_cancelled()
            try:
                item = build_service(svc.as_dict())
            except Exception:  # service deleted mid-enumeration
                skipped += 1
                continue
            if item:
                r.items.append(item)
        if skipped:
            r.warnings.append(f"{skipped} service(s) vanished or were unreadable during collection")
        return r
