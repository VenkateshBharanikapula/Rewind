"""Network adapters and IP/DNS/gateway/proxy configuration (no traffic inspection of any kind)."""
from __future__ import annotations

import sys

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import clean_str, looks_like_vpn, split_list
from rewind.windows.registry import RegistryKeyNotFound, RegistryReader, read_values_safe

TCPIP_IF = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
NET_CLASS = r"SYSTEM\CurrentControlSet\Control\Network\{4D36E972-E325-11CE-BFC1-08002BE10318}"
INET = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


def build_interface_config(guid: str, name: str, v: dict) -> Item:
    dhcp = bool(v.get("EnableDHCP", 0))
    dns = split_list(v.get("NameServer")) or split_list(v.get("DhcpNameServer"))
    gateway = split_list(v.get("DefaultGateway")) or split_list(v.get("DhcpDefaultGateway"))
    ip = split_list(v.get("IPAddress")) if not dhcp else split_list(v.get("DhcpIPAddress"))
    return Item("network_config", guid, f"{name} configuration", {
        "interface": name, "dhcp": dhcp, "dns_servers": dns, "dns_source": "manual" if v.get("NameServer") else "dhcp",
        "gateway": gateway, "ip_address": ip,
    })


def build_proxy(v: dict) -> Item:
    return Item("network_config", "proxy", "Proxy settings", {
        "interface": "(system proxy)", "proxy_enabled": bool(v.get("ProxyEnable", 0)),
        "proxy_server": clean_str(v.get("ProxyServer")), "auto_config_url": clean_str(v.get("AutoConfigURL")),
    })


class NetworkCollector(Collector):
    name = "network"
    version = "1"
    tier = "light"
    entity_types = ("network_adapter", "network_config")
    source = "registry+psutil"

    def __init__(self, reader: RegistryReader | None = None, adapters: list[dict] | None = None):
        self.reader = reader
        self._adapters = adapters  # injected for tests

    def available(self):
        if self.reader is None and sys.platform != "win32":
            return False, "Windows only"
        return True, ""

    def _adapter_rows(self) -> list[dict]:
        if self._adapters is not None:
            return self._adapters
        import psutil

        stats = psutil.net_if_stats()
        rows = []
        for name, addrs in psutil.net_if_addrs().items():
            mac = next((a.address for a in addrs if getattr(a.family, "name", "") in ("AF_LINK", "AF_PACKET")), "")
            if name.lower().startswith("loopback") or name == "lo":
                continue
            rows.append({"name": name, "mac": mac, "up": bool(stats[name].isup) if name in stats else False})
        return rows

    def collect(self, ctx: CollectContext) -> CollectionResult:
        from rewind.collectors.windows.os_hw import _default_reader

        r = self.new_result()
        for row in self._adapter_rows():
            name = row["name"]
            r.items.append(Item("network_adapter", name, name, {
                "name": name, "mac": row.get("mac", ""), "status": "up" if row.get("up") else "down",
                "vpn_like": looks_like_vpn(name),
            }))
        reader = self.reader or _default_reader()
        try:
            guids = reader.subkeys("HKLM", TCPIP_IF)
        except RegistryKeyNotFound:
            guids = []
            r.warnings.append("Tcpip interface key missing")
        for guid in guids:
            conn = read_values_safe(reader, "HKLM", f"{NET_CLASS}\\{guid}\\Connection")
            if not conn or not conn.get("Name"):
                continue  # not a user-visible connection
            vals = read_values_safe(reader, "HKLM", f"{TCPIP_IF}\\{guid}") or {}
            r.items.append(build_interface_config(guid, str(conn["Name"]), vals))
        r.items.append(build_proxy(read_values_safe(reader, "HKCU", INET) or {}))
        return r
