"""Explainable change significance. Every level comes with the reasons (factors) behind it.

Score = base points for the kind of change + modifier points, capped at 100.
Level thresholds: <10 INFO, <25 LOW, <45 MEDIUM, <70 HIGH, else CRITICAL.
"""
from __future__ import annotations

from rewind.core.constants import Severity
from rewind.domain.models import Change
from rewind.normalization.normalizers import is_user_writable_path

THRESHOLDS = ((70, Severity.CRITICAL), (45, Severity.HIGH), (25, Severity.MEDIUM), (10, Severity.LOW))

NETWORK_CRITICAL_FIELDS = {"dns_servers", "gateway", "proxy_enabled", "proxy_server", "auto_config_url"}
SECURITY_WEAKENING = {"uac": "off", "defender_policy": "yes", "defender_realtime": "yes",
                      "fw_domain": "off", "fw_private": "off", "fw_public": "off", "rdp": "allowed"}


def level_for(score: int) -> Severity:
    for limit, sev in THRESHOLDS:
        if score >= limit:
            return sev
    return Severity.INFO


def _base(c: Change) -> tuple[int, str]:
    t, k = c.entity_type, c.change_type
    f = {x.field for x in c.field_changes}
    a = c.attrs
    if t == "application":
        if k == "added":
            return 20, "New application installed"
        if k == "removed":
            return 15, "Application uninstalled"
        return (12, "Application updated") if "version" in f else (8, "Application details changed")
    if t == "service":
        if k == "added":
            return 35, "New service installed"
        if k == "removed":
            return 15, "Service removed"
        if "start_type" in f:
            return 30, "Service startup mode changed"
        return 20, "Service configuration changed"
    if t == "startup":
        if k == "added":
            return 40, "New program set to run at sign-in/boot"
        if k == "removed":
            return 12, "Startup entry removed"
        return 15, "Startup entry changed"
    if t == "driver":
        if k == "added":
            return 35, "New driver installed"
        if k == "removed":
            return 25, "Driver removed"
        return 35, "Driver changed"
    if t == "scheduled_task":
        if (a.get("path") or "").lower().startswith("\\microsoft\\windows"):
            return 6, "Built-in Windows scheduled task changed"
        return (38 if k == "added" else 15), f"Scheduled task {k}"
    if t == "network_adapter":
        if a.get("vpn_like"):
            return 50, f"VPN/tunnel adapter {k}"
        return (30 if k != "modified" else 8), f"Network adapter {k}"
    if t == "network_config":
        if f & NETWORK_CRITICAL_FIELDS or k != "modified":
            return 55, "Network configuration (DNS/gateway/proxy) changed"
        return 25, "IP configuration changed"
    if t == "security":
        return 60, "Security-relevant setting changed"
    if t == "environment":
        if str(a.get("name", "")).lower() == "path":
            return 35, "PATH environment variable changed"
        return 8, "Environment variable changed"
    if t == "os":
        return 30, "Windows version/build changed"
    if t == "hardware":
        return 35, "Hardware configuration changed"
    if t == "storage_volume":
        return 10, "Storage volume changed"
    return 5, "Configuration changed"


def assess(c: Change) -> Change:
    """Fill severity, score, why and factors on a change (mutates and returns it)."""
    base = _base(c)
    points, reason = base
    factors: list[tuple[str, int]] = [(reason, points)]
    a = c.attrs
    auto = a.get("start_type") == "automatic"
    persistent_kinds = ("service", "startup", "scheduled_task")

    if c.entity_type in persistent_kinds and c.change_type != "removed":
        exe = a.get("executable") or a.get("command") or ""
        if c.entity_type == "service" and auto and (c.change_type == "added" or any(x.field == "start_type" for x in c.field_changes)):
            factors.append(("Configured to start automatically", 15))
        if is_user_writable_path(exe):
            factors.append(("Runs from a user-writable location", 10))
        if a.get("signed") is False:
            factors.append(("Executable is not digitally signed", 15))
        if a.get("run_as", "").lower() in ("localsystem", "nt authority\\system", "system"):
            factors.append(("Runs with SYSTEM privileges", 5))
    if c.entity_type == "driver" and a.get("signed") is False:
        factors.append(("Driver is not signed", 15))
    if c.entity_type == "security":
        weakened = SECURITY_WEAKENING.get(c.entity_key) == a.get("value")
        if weakened:
            factors.append(("Change weakens a protection", 15))
    if c.entity_type == "network_config" and any(x.field == "dns_servers" for x in c.field_changes):
        new = next(x.new for x in c.field_changes if x.field == "dns_servers")
        if new and not all(str(s).startswith(("192.168.", "10.", "172.")) for s in new):
            factors.append(("DNS now points outside the local network", 5))

    score = min(100, sum(p for _, p in factors))
    c.score = score
    c.factors = factors
    c.severity = level_for(score)
    detail = ", ".join(f"{label} (+{pts})" for label, pts in factors)
    c.why = f"{reason}. Score {score}: {detail}."
    return c


def assess_all(changes: list[Change]) -> list[Change]:
    return [assess(c) for c in changes]
