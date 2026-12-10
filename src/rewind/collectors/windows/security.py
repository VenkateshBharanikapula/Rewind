"""A short list of security-relevant settings read from documented registry locations."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.windows.registry import RegistryReader, read_values_safe

FW = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
SETTINGS = [
    # key, label, hive, path, value name, meaning of the raw value
    ("uac", "User Account Control (UAC)", "HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "EnableLUA", {1: "on", 0: "off"}),
    ("uac_prompt", "UAC prompt behaviour for admins", "HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "ConsentPromptBehaviorAdmin", None),
    ("defender_policy", "Defender disabled by policy", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows Defender", "DisableAntiSpyware", {1: "yes", 0: "no"}),
    ("defender_realtime", "Defender real-time protection disabled by policy", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows Defender\Real-Time Protection", "DisableRealtimeMonitoring", {1: "yes", 0: "no"}),
    ("fw_domain", "Firewall (domain profile)", "HKLM", FW + r"\DomainProfile", "EnableFirewall", {1: "on", 0: "off"}),
    ("fw_private", "Firewall (private profile)", "HKLM", FW + r"\StandardProfile", "EnableFirewall", {1: "on", 0: "off"}),
    ("fw_public", "Firewall (public profile)", "HKLM", FW + r"\PublicProfile", "EnableFirewall", {1: "on", 0: "off"}),
    ("rdp", "Remote Desktop connections", "HKLM", r"SYSTEM\CurrentControlSet\Control\Terminal Server", "fDenyTSConnections", {0: "allowed", 1: "blocked"}),
]


class SecurityCollector(Collector):
    name = "security"
    version = "1"
    tier = "full"
    entity_types = ("security",)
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
        for key, label, hive, path, value, meaning in SETTINGS:
            vals = read_values_safe(reader, hive, path)
            raw = vals.get(value) if vals else None
            shown = "not configured" if raw is None else (meaning.get(raw, str(raw)) if meaning else str(raw))
            r.items.append(Item("security", key, label, {"setting": label, "value": shown}))
        return r
