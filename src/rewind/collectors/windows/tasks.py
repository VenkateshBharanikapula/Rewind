"""Scheduled tasks via the Task Scheduler API (PowerShell cmdlets; locale-independent JSON)."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import clean_str, extract_executable
from rewind.windows.powershell import run_powershell_json

SCRIPT = (
    "Get-ScheduledTask | ForEach-Object { [pscustomobject]@{ "
    "Path=$_.TaskPath; Name=$_.TaskName; Disabled=($_.State -eq 'Disabled'); Author=$_.Author; "
    "Execute=((@($_.Actions) | ForEach-Object { $_.Execute }) -join ';'); "
    "Triggers=((@($_.Triggers) | ForEach-Object { $_.CimClass.CimClassName -replace 'MSFT_TaskTrigger','' }) -join ';'); "
    "RunAs=$_.Principal.UserId } } | ConvertTo-Json -Compress -Depth 2"
)


def build_task(row: dict) -> Item | None:
    name, path = clean_str(row.get("Name")), clean_str(row.get("Path")) or "\\"
    if not name:
        return None
    full = f"{path}{name}"
    execute = clean_str(row.get("Execute"))
    return Item("scheduled_task", full, name, {
        "name": name, "path": path, "enabled": not bool(row.get("Disabled")),
        "author": clean_str(row.get("Author")), "executable": extract_executable(execute),
        "command": execute, "triggers": sorted(t for t in clean_str(row.get("Triggers")).split(";") if t),
        "run_as": clean_str(row.get("RunAs")),
    })


class ScheduledTasksCollector(Collector):
    name = "scheduled_tasks"
    version = "1"
    tier = "full"
    heavy = True
    entity_types = ("scheduled_task",)
    source = "task-scheduler"
    timeout_s = 120

    def available(self):
        return (sys.platform == "win32", "Windows only")

    def collect(self, ctx: CollectContext) -> CollectionResult:
        r = self.new_result()
        for row in run_powershell_json(SCRIPT, timeout=100):
            item = build_task(row)
            if item:
                r.items.append(item)
        return r
