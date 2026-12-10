"""Signed device drivers via WMI (Win32_PnPSignedDriver), read through hardened PowerShell."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import clean_str
from rewind.windows.powershell import run_powershell_json

SCRIPT = (
    "Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceName } | "
    "Select-Object DeviceName,DriverProviderName,DriverVersion,InfName,DeviceClass,IsSigned,DeviceID,"
    "@{n='DriverDate';e={ if($_.DriverDate){ $_.DriverDate.ToString('yyyy-MM-dd') } }} | "
    "ConvertTo-Json -Compress -Depth 2"
)


def build_driver(row: dict) -> Item | None:
    device = clean_str(row.get("DeviceName"))
    device_id = clean_str(row.get("DeviceID"))
    if not device or not device_id:
        return None
    return Item("driver", device_id, device, {
        "device": device,
        "provider": clean_str(row.get("DriverProviderName")),
        "version": clean_str(row.get("DriverVersion")),
        "date": clean_str(row.get("DriverDate")),
        "inf": clean_str(row.get("InfName")),
        "device_class": clean_str(row.get("DeviceClass")),
        "signed": bool(row.get("IsSigned")) if row.get("IsSigned") is not None else None,
    })


class DriversCollector(Collector):
    name = "drivers"
    version = "1"
    tier = "full"
    heavy = True
    entity_types = ("driver",)
    source = "wmi"
    timeout_s = 120

    def available(self):
        return (sys.platform == "win32", "Windows only")

    def collect(self, ctx: CollectContext) -> CollectionResult:
        r = self.new_result()
        seen = set()
        for row in run_powershell_json(SCRIPT, timeout=100):
            item = build_driver(row)
            if item and item.natural_key not in seen:
                seen.add(item.natural_key)
                r.items.append(item)
        return r
