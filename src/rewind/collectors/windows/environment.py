"""System and user environment variables. Values of secret-looking variables are never stored."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import is_secret_name
from rewind.windows.registry import RegistryReader, read_values_safe

SYSTEM_ENV = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
USER_ENV = "Environment"


class EnvironmentCollector(Collector):
    name = "environment"
    version = "1"
    tier = "full"
    entity_types = ("environment",)
    source = "registry"
    required = False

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
        for hive, path, scope in (("HKLM", SYSTEM_ENV, "system"), ("HKCU", USER_ENV, "user")):
            vals = read_values_safe(reader, hive, path)
            if vals is None:
                r.warnings.append(f"{scope} environment not readable")
                continue
            for name, value in vals.items():
                shown = "<redacted>" if is_secret_name(name) else str(value)
                r.items.append(Item("environment", f"{scope}:{name}", f"{name} ({scope})",
                                    {"name": name, "scope": scope, "value": shown}))
        return r
