"""A simulated machine. Only ever written to a separate simulation database (meta simulation=1)."""
from __future__ import annotations


from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, EventRecord, Item, Metric

BASELINE_APPS = [
    ("Google Chrome", "Google LLC", "140.0.7339.80"), ("Mozilla Firefox", "Mozilla", "141.0"),
    ("Microsoft Edge", "Microsoft Corporation", "140.0.3485.54"), ("Visual Studio Code", "Microsoft Corporation", "1.103.2"),
    ("7-Zip", "Igor Pavlov", "24.08"), ("VLC media player", "VideoLAN", "3.0.21"), ("Discord", "Discord Inc.", "1.0.9201"),
    ("OneDrive", "Microsoft Corporation", "25.150.0803"), ("NVIDIA Graphics Driver", "NVIDIA Corporation", "576.52"),
    ("Git", "The Git Development Community", "2.50.1"), ("Python 3.12", "Python Software Foundation", "3.12.6"),
    ("Notepad++", "Notepad++ Team", "8.8.1"), ("Zoom Workplace", "Zoom", "6.5.8"), ("Spotify", "Spotify AB", "1.2.70"),
]
BASELINE_STARTUP = ["OneDrive", "Discord", "Google Chrome", "Spotify", "SecurityHealth", "RtkAudUService"]
BASELINE_SERVICES = [
    ("Spooler", "Print Spooler", "automatic", r"C:\Windows\System32\spoolsv.exe", "LocalSystem"),
    ("wuauserv", "Windows Update", "manual", r"C:\Windows\System32\svchost.exe", "LocalSystem"),
    ("Dnscache", "DNS Client", "automatic", r"C:\Windows\System32\svchost.exe", "NetworkService"),
    ("WinDefend", "Microsoft Defender Antivirus Service", "automatic", r"C:\ProgramData\Microsoft\Windows Defender\MsMpEng.exe", "LocalSystem"),
    ("NVDisplay.ContainerLocalSystem", "NVIDIA Display Container LS", "automatic", r"C:\Program Files\NVIDIA Corporation\Display.NvContainer\NVDisplay.Container.exe", "LocalSystem"),
]


class World:
    def __init__(self, app_count: int = 150):
        self.items: dict[tuple[str, str], Item] = {}
        self.pending_metrics: list[Metric] = []
        self.pending_events: list[EventRecord] = []
        self._seed(app_count)

    def _put(self, etype: str, key: str, name: str, attrs: dict) -> None:
        self.items[(etype, key)] = Item(etype, key, name, attrs)

    def _seed(self, app_count: int) -> None:
        self._put("os", "windows", "Windows 11 Pro", {"product_name": "Windows 11 Pro", "display_version": "24H2",
                                                         "build": "26100", "ubr": 4770, "edition": "Professional", "architecture": "AMD64"})
        self._put("hardware", "system", "System hardware", {"cpu": "AMD Ryzen 7 5800X", "cpu_cores": 8, "ram_gb": 32})
        for i in range(app_count):
            if i < len(BASELINE_APPS):
                n, p, v = BASELINE_APPS[i]
            else:
                n, p, v = f"Sample Utility {i - len(BASELINE_APPS) + 1:03d}", "Sample Vendor", f"1.{i % 9}.{i % 20}"
            self.install_app(n, v, p, key=f"machine:{{SIM-{i:04d}}}")
        for name in BASELINE_STARTUP:
            self.add_startup(name, rf"C:\Program Files\{name}\{name}.exe")
        for name, disp, start, exe, user in BASELINE_SERVICES:
            self.add_service(name, disp, start, exe, user)
        for n, ver in (("NVIDIA GeForce RTX 4070", "32.0.15.7652"), ("Realtek High Definition Audio", "6.0.9640.1"),
                       ("Intel(R) Wi-Fi 6E AX211", "23.80.0.2")):
            self.set_driver(n, ver, "NVIDIA" if "NVIDIA" in n else "Vendor")
        for name, mac in (("Ethernet", "AA-BB-CC-00-11-22"), ("Wi-Fi", "AA-BB-CC-00-11-33")):
            self._put("network_adapter", name, name, {"name": name, "mac": mac, "status": "up", "vpn_like": False})
        self.set_dns("Ethernet", ["192.168.1.1"])
        self._put("network_config", "proxy", "Proxy settings", {"interface": "(system proxy)", "proxy_enabled": False,
                                                                  "proxy_server": "", "auto_config_url": ""})
        self._put("storage_volume", "C:", "C:", {"mount": "C:\\", "filesystem": "NTFS", "total_gb": 953})
        for key, label, value in (("uac", "User Account Control (UAC)", "on"), ("fw_public", "Firewall (public profile)", "on")):
            self._put("security", key, label, {"setting": label, "value": value})

    # --- mutations used by scenarios -------------------------------------------------
    def install_app(self, name: str, version: str, publisher: str, key: str | None = None) -> str:
        key = key or f"machine:{{SIM-{abs(hash(name)) % 10**8}}}"
        self._put("application", key, name, {"name": name, "publisher": publisher, "version": version, "install_date": None,
                                              "scope": "machine", "source": "registry", "confidence": "high"})
        return key

    def find_app(self, name: str) -> str:
        return next(k for (t, k), it in self.items.items() if t == "application" and it.display_name == name)

    def update_app(self, name: str, version: str) -> None:
        key = self.find_app(name)
        it = self.items[("application", key)]
        self.items[("application", key)] = Item("application", key, name, {**it.attrs, "version": version})

    def remove_app(self, name: str) -> None:
        del self.items[("application", self.find_app(name))]

    def add_startup(self, name: str, exe: str, location: str = "HKCU Run") -> None:
        self._put("startup", f"{location}:{name}", name, {"name": name, "location": location, "command": f'"{exe}"',
                                                           "executable": exe, "state": "enabled", "kind": "registry"})

    def add_service(self, name: str, display: str, start: str, exe: str, run_as: str = "LocalSystem") -> None:
        self._put("service", name, display, {"name": name, "display_name": display, "start_type": start,
                                              "executable": exe, "command": f'"{exe}"', "run_as": run_as})

    def set_service_start(self, name: str, start: str) -> None:
        it = self.items[("service", name)]
        self.items[("service", name)] = Item("service", name, it.display_name, {**it.attrs, "start_type": start})

    def set_driver(self, device: str, version: str, provider: str) -> None:
        self._put("driver", f"PCI\\SIM\\{device}", device, {"device": device, "provider": provider, "version": version,
                                                              "date": "2025-06-01", "inf": "oem.inf", "device_class": "DISPLAY", "signed": True})

    def update_driver(self, device: str, version: str) -> None:
        key = f"PCI\\SIM\\{device}"
        it = self.items[("driver", key)]
        self.items[("driver", key)] = Item("driver", key, device, {**it.attrs, "version": version})

    def add_task(self, name: str, exe: str, triggers: list[str]) -> None:
        self._put("scheduled_task", f"\\{name}", name, {"name": name, "path": "\\", "enabled": True, "author": "",
                                                          "executable": exe, "command": exe, "triggers": triggers, "run_as": "SYSTEM"})

    def set_dns(self, interface: str, servers: list[str]) -> None:
        self._put("network_config", f"IF-{interface}", f"{interface} configuration", {
            "interface": interface, "dhcp": True, "dns_servers": servers, "dns_source": "manual",
            "gateway": ["192.168.1.1"], "ip_address": ["192.168.1.50"]})

    def add_adapter(self, name: str, vpn: bool = False) -> None:
        self._put("network_adapter", name, name, {"name": name, "mac": "AA-BB-CC-99-99-99", "status": "up", "vpn_like": vpn})

    def count(self, etype: str) -> int:
        return sum(1 for (t, _k) in self.items if t == etype)


class SimulatedCollector(Collector):
    """Serves the simulated world; behaves like a real collector so the whole pipeline is exercised."""

    def __init__(self, world: World, name: str, types: tuple[str, ...], tier: str = "full", heavy: bool = False,
                 drain: bool = False):
        self.world, self.name, self.entity_types, self.tier, self.heavy = world, name, types, tier, heavy
        self.source = "simulation"
        self._drain = drain

    def collect(self, ctx: CollectContext) -> CollectionResult:
        r = self.new_result()
        r.items = [it for (t, _k), it in self.world.items.items() if t in self.entity_types]
        if self._drain:
            r.metrics, self.world.pending_metrics = self.world.pending_metrics, []
            r.events, self.world.pending_events = self.world.pending_events, []
        return r


def simulated_collectors(world: World) -> list[Collector]:
    return [
        SimulatedCollector(world, "os", ("os", "hardware")),
        SimulatedCollector(world, "applications", ("application",)),
        SimulatedCollector(world, "services", ("service",)),
        SimulatedCollector(world, "startup", ("startup",)),
        SimulatedCollector(world, "drivers", ("driver",), heavy=True),
        SimulatedCollector(world, "scheduled_tasks", ("scheduled_task",), heavy=True),
        SimulatedCollector(world, "network", ("network_adapter", "network_config"), tier="light"),
        SimulatedCollector(world, "security", ("security",)),
        SimulatedCollector(world, "storage", ("storage_volume",), tier="light"),
        SimulatedCollector(world, "system_metrics", (), tier="light", drain=True),
    ]
