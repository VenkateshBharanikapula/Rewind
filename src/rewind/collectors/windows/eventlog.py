"""Curated Windows Event Log queries (not the whole log) normalized into Rewind events."""
from __future__ import annotations

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import timedelta

from rewind.collectors.base import CollectContext, Collector
from rewind.core.clock import parse_iso, utcnow
from rewind.core.errors import CollectorFailure
from rewind.domain.models import CollectionResult, EventRecord, Metric

NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"


# (log, provider filter or None, event id, category)
QUERIES = [
    ("System", "Service Control Manager", 7045, "service_install"),
    ("Application", "MsiInstaller", 11707, "install"),
    ("Application", "MsiInstaller", 11724, "uninstall"),
    ("System", "Microsoft-Windows-WindowsUpdateClient", 19, "windows_update"),
    ("Microsoft-Windows-Diagnostics-Performance/Operational", None, 100, "boot"),
    ("System", "Microsoft-Windows-Kernel-Power", 41, "unexpected_shutdown"),
    ("System", "Display", 4101, "display_driver_reset"),
]


def build_xpath(provider: str | None, event_id: int, window_ms: int) -> str:
    cond = f"EventID={event_id}"
    if provider:
        cond += f" and Provider[@Name='{provider}']"
    return f"*[System[({cond}) and TimeCreated[timediff(@SystemTime) <= {int(window_ms)}]]]"


def parse_wevtutil_xml(text: str) -> list[ET.Element]:
    text = re.sub(r"<\?xml[^>]*\?>", "", text)
    root = ET.fromstring(f"<Events>{text}</Events>")
    return list(root)


def _data(event: ET.Element) -> dict[str, str]:
    out: dict[str, str] = {}
    for i, d in enumerate(event.iter(f"{NS}Data")):
        out[d.attrib.get("Name") or f"_{i}"] = (d.text or "").strip()
    return out


def normalize_event(event: ET.Element, category: str) -> tuple[EventRecord | None, Metric | None]:
    sysel = event.find(f"{NS}System")
    if sysel is None:
        return None, None
    eid = int((sysel.findtext(f"{NS}EventID") or "0").strip() or 0)
    tc = sysel.find(f"{NS}TimeCreated")
    stamp = tc.attrib.get("SystemTime") if tc is not None else None
    if not stamp:
        return None, None
    ts = parse_iso(re.sub(r"(\.\d{6})\d*Z", r"\1Z", stamp))
    provider = (sysel.find(f"{NS}Provider").attrib.get("Name", "")) if sysel.find(f"{NS}Provider") is not None else ""
    rec_id = sysel.findtext(f"{NS}EventRecordID") or ""
    data = _data(event)
    metric = None
    if category == "service_install":
        name = data.get("ServiceName", "")
        summary = f"Service installed: {name} ({data.get('ImagePath', '')})"
        subject = name
    elif category in ("install", "uninstall"):
        msg = " ".join(data.values())
        m = re.search(r"Product:\s*(.+?)\s+--", msg)
        subject = m.group(1) if m else ""
        summary = f"{'Installed' if category == 'install' else 'Uninstalled'} via Windows Installer: {subject or msg[:80]}"
    elif category == "windows_update":
        subject = data.get("updateTitle", "")
        summary = f"Windows Update installed: {subject}"
    elif category == "boot":
        ms = float(data.get("BootTime", 0) or 0)
        subject = "boot"
        summary = f"Boot completed in {ms / 1000:.0f} s"
        if ms:
            metric = Metric("boot_duration_s", ms / 1000, ts)
    elif category == "unexpected_shutdown":
        subject, summary = "power", "System restarted without a clean shutdown"
    elif category == "display_driver_reset":
        subject, summary = "display", "Display driver stopped responding and recovered"
    else:
        subject, summary = "", f"Event {eid} from {provider}"
    return EventRecord(ts, provider or "eventlog", eid, category, summary, subject, f"record:{rec_id}"), metric


class EventLogCollector(Collector):
    name = "event_log"
    version = "1"
    tier = "full"
    heavy = True
    entity_types = ()
    source = "windows-event-log"
    required = False
    timeout_s = 60

    def available(self):
        return (sys.platform == "win32", "Windows only")

    def _query(self, log: str, xpath: str) -> str:
        exe = (__import__("os").environ.get("SystemRoot", r"C:\Windows")) + r"\System32\wevtutil.exe"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [exe, "qe", log, f"/q:{xpath}", "/c:200", "/rd:true", "/f:xml"],
            capture_output=True, timeout=30, shell=False, creationflags=flags,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace").strip()[:200]
            raise CollectorFailure("ACCESS_DENIED" if "denied" in err.lower() else "WEVTUTIL_ERROR", err)
        return proc.stdout.decode("utf-8", "replace")

    def collect(self, ctx: CollectContext) -> CollectionResult:
        r = self.new_result()
        since = ctx.events_since or (utcnow() - timedelta(days=7))
        window_ms = int(max(60, (utcnow() - since).total_seconds() + 60) * 1000)
        failures = 0
        for log, provider, eid, category in QUERIES:
            ctx.check_cancelled()
            try:
                xml = self._query(log, build_xpath(provider, eid, window_ms))
                for ev in parse_wevtutil_xml(xml):
                    rec, metric = normalize_event(ev, category)
                    if rec:
                        r.events.append(rec)
                    if metric:
                        r.metrics.append(metric)
            except (CollectorFailure, subprocess.TimeoutExpired, ET.ParseError, OSError) as exc:
                failures += 1
                r.warnings.append(f"{log} {eid}: {exc}")
        if failures == len(QUERIES):
            r.status = "failed"
            r.errors.append(__import__("rewind.domain.models", fromlist=["CollectorError"]).CollectorError(
                "ALL_QUERIES_FAILED", "No event log query succeeded (see warnings)"))
        elif failures:
            r.status = "partial"
        return r
