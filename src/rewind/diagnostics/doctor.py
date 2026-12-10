"""`rewind doctor`: verify every collector and prerequisite on this machine, with timings and plain reasons."""
from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from dataclasses import dataclass

from rewind.collectors.base import Collector
from rewind.collectors.runner import run_collectors
from rewind.core.clock import parse_iso, utcnow
from rewind.windows.privileges import is_admin


@dataclass
class Check:
    name: str
    status: str        # ok | warn | fail | skip
    detail: str
    ms: int = 0


def run_doctor(collectors: list[Collector], svc=None, timeout_s: float = 120) -> list[Check]:
    out: list[Check] = []
    add = lambda n, s, d, ms=0: out.append(Check(n, s, d, ms))
    add("Python", "ok" if sys.version_info >= (3, 12) else "fail", platform.python_version())
    add("Platform", "ok" if sys.platform == "win32" else "warn",
        platform.platform() + ("" if sys.platform == "win32" else " (Windows collectors will be skipped)"))
    add("Administrator", "ok" if is_admin() else "warn",
        "running elevated" if is_admin() else "standard user (fine; some Event Log/registry areas may be partial)")
    for mod, why in (("psutil", "required"), ("PySide6", "needed for the desktop app and PDF export"), ("win32serviceutil", "optional: Windows Service")):
        found = importlib.util.find_spec(mod) is not None
        add(f"Module {mod}", "ok" if found else ("fail" if why == "required" else "warn"), "installed" if found else f"missing ({why})")
    add("nvidia-smi", "ok" if shutil.which("nvidia-smi") else "skip", shutil.which("nvidia-smi") or "not found (GPU temperature/clock will show n/a)")
    for r in run_collectors(collectors, default_timeout_s=timeout_s):
        if r.status == "ok":
            warn = f"; {len(r.warnings)} warning(s)" if r.warnings else ""
            add(f"Collector {r.collector}", "ok", f"{len(r.items)} items, {len(r.metrics)} metrics, {len(r.events)} events{warn}", r.duration_ms)
        elif r.status == "skipped":
            add(f"Collector {r.collector}", "skip", "; ".join(e.message for e in r.errors), r.duration_ms)
        else:
            reason = "; ".join(f"{e.code}: {e.message}" for e in r.errors) or "; ".join(r.warnings[:2])
            add(f"Collector {r.collector}", "warn" if r.status == "partial" else "fail", f"{r.status.upper()} - {reason}", r.duration_ms)
    if svc is not None:
        info = svc.db_info()
        add("Database", "ok", f"{info['path']} ({info['size_bytes'] / 1e6:.1f} MB, schema v{info['schema_version']})")
        hb = svc.repo.get_meta("monitor_heartbeat")
        if hb and (utcnow() - parse_iso(hb)).total_seconds() < 300:
            add("Monitor", "ok", "running")
        else:
            add("Monitor", "warn", "not running - start it with `rewind monitor` or from the app")
        last = svc.repo.latest_snapshot()
        add("Last snapshot", "ok" if last else "warn", f"#{last['id']} {last['status']} at {last['started_at']}" if last else "none yet")
    return out


def format_doctor(checks: list[Check]) -> str:
    icon = {"ok": "[ OK ]", "warn": "[WARN]", "fail": "[FAIL]", "skip": "[skip]"}
    w = max(len(c.name) for c in checks)
    lines = [f"{icon[c.status]} {c.name.ljust(w)}  {c.detail}" + (f"  ({c.ms} ms)" if c.ms else "") for c in checks]
    worst = "fail" if any(c.status == "fail" for c in checks) else "warn" if any(c.status == "warn" for c in checks) else "ok"
    lines.append("")
    lines.append({"ok": "Everything looks healthy.", "warn": "Works, with warnings above.", "fail": "Problems found - see [FAIL] lines."}[worst])
    return "\n".join(lines)
