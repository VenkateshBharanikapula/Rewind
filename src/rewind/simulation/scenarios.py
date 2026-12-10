"""Scripted scenarios. `rewind simulate --scenario NAME` builds a fresh simulation database."""
from __future__ import annotations

from datetime import datetime, timedelta

from rewind.core.clock import UTC, ManualClock
from rewind.domain.models import EventRecord, Metric
from rewind.services.facade import RewindService
from rewind.simulation.world import World, simulated_collectors

SCENARIOS: dict[str, str] = {
    "software-install": "Install an application that adds a startup entry, a service and a scheduled task.",
    "software-remove": "Uninstall an application.",
    "software-update": "Update two applications.",
    "service-created": "A new auto-start service appears.",
    "startup-added": "A new startup entry appears.",
    "driver-update": "Update the NVIDIA graphics driver.",
    "dns-change": "DNS servers change to a public resolver.",
    "adapter-change": "A VPN adapter appears.",
    "task-added": "A new scheduled task is created.",
    "demo-slowdown": "Full demo: install + startup + service + task, DNS change, rising CPU, slower boot.",
}


def default_base(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return (now - timedelta(days=1)).astimezone().replace(hour=13, minute=0, second=0, microsecond=0).astimezone(UTC)


class Runner:
    def __init__(self, svc: RewindService, world: World, clock: ManualClock):
        self.svc, self.world, self.clock = svc, world, clock

    def at(self, t: datetime) -> None:
        self.clock.set(t)

    def snap(self, t: datetime, kind: str = "full") -> None:
        self.at(t)
        self.svc.take_snapshot(kind, trigger="simulation")

    def metrics(self, start: datetime, minutes: int, step: int, cpu: float, mem: float) -> None:
        t = start
        end = start + timedelta(minutes=minutes)
        while t < end:
            self.world.pending_metrics += [Metric("cpu_usage_pct", cpu + (hash(t.minute) % 7) / 10, t),
                                           Metric("mem_used_pct", mem, t)]
            t += timedelta(minutes=step)

    def event(self, t: datetime, source: str, eid: int, category: str, summary: str, subject: str = "") -> None:
        self.world.pending_events.append(EventRecord(t, source, eid, category, summary, subject))


def _install_app(r: Runner, t: datetime) -> None:
    r.event(t + timedelta(seconds=5), "MsiInstaller", 11707, "install", "Installed via Windows Installer: XYZ Cleaner", "XYZ Cleaner")
    r.world.install_app("XYZ Cleaner", "2.1.0", "XYZ Software Ltd")
    r.snap(t + timedelta(seconds=20))
    r.event(t + timedelta(minutes=1, seconds=8), "Service Control Manager", 7045, "service_install", "Service installed: XYZUpdater", "XYZUpdater")
    r.world.add_startup("XYZ Cleaner", r"C:\Program Files\XYZ Cleaner\xyzcleaner.exe")
    r.world.add_service("XYZUpdater", "XYZ Updater", "automatic", r"C:\Program Files\XYZ Cleaner\updater.exe")
    r.snap(t + timedelta(minutes=1, seconds=30))
    r.world.add_task("XYZ Cleaner Scheduled Scan", r"C:\Program Files\XYZ Cleaner\scan.exe", ["Logon", "Daily"])
    r.snap(t + timedelta(minutes=2, seconds=30))


def run_scenario(name: str, db_file, base: datetime | None = None) -> RewindService:
    if name not in SCENARIOS:
        raise ValueError(f"unknown scenario {name!r}; choose one of: {', '.join(SCENARIOS)}")
    world = World()
    base = base or default_base()
    clock = ManualClock(base)
    from rewind.config.settings import Settings

    svc = RewindService(db_file, Settings(), simulation=True, collectors=simulated_collectors(world))
    svc.repo.set_meta("simulation", "1")
    # patch the snapshot clock: SnapshotEngine takes the injected clock
    from rewind.snapshots.engine import SnapshotEngine

    def take(kind="full", trigger="manual"):
        return SnapshotEngine(svc.repo, svc.collectors, clock=clock, timeout_s=30).take(kind, trigger)

    svc.take_snapshot = take  # type: ignore[method-assign]
    r = Runner(svc, world, clock)

    # baseline: boots and idle metrics before the scenario starts
    r.event(base - timedelta(hours=6), "Microsoft-Windows-Diagnostics-Performance", 100, "boot", "Boot completed in 25 s", "boot")
    r.world.pending_metrics.append(Metric("boot_duration_s", 25.0, base - timedelta(hours=6)))
    r.metrics(base - timedelta(hours=1), 60, 10, 3.2, 45.0)
    r.snap(base)                                        # baseline (no changes reported)
    t0 = base + timedelta(hours=1, minutes=3)           # 14:03 by default

    if name in ("software-install", "demo-slowdown"):
        _install_app(r, t0)
    elif name == "software-remove":
        r.world.remove_app("7-Zip"); r.snap(t0)
    elif name == "software-update":
        r.world.update_app("Google Chrome", "141.0.7390.55"); r.world.update_app("Discord", "1.0.9205"); r.snap(t0)
    elif name == "service-created":
        r.world.add_service("AcmeSync", "Acme Sync Service", "automatic", r"C:\Program Files\Acme\sync.exe"); r.snap(t0)
    elif name == "startup-added":
        r.world.add_startup("Acme Tray", r"C:\Program Files\Acme\tray.exe"); r.snap(t0)
    elif name == "driver-update":
        r.world.update_driver("NVIDIA GeForce RTX 4070", "32.0.15.7711"); r.snap(t0)
    elif name == "dns-change":
        r.world.set_dns("Ethernet", ["8.8.8.8"]); r.snap(t0, "light")
    elif name == "adapter-change":
        r.world.add_adapter("OpenVPN TAP-Windows Adapter", vpn=True); r.snap(t0, "light")
    elif name == "task-added":
        r.world.add_task("Acme Nightly Job", r"C:\Program Files\Acme\job.exe", ["Daily"]); r.snap(t0)

    if name == "demo-slowdown":
        t_dns = base + timedelta(hours=1, minutes=22)
        r.world.set_dns("Ethernet", ["8.8.8.8"])
        r.snap(t_dns, "light")
        r.metrics(base + timedelta(hours=1, minutes=10), 50, 10, 9.4, 52.0)
        for k in range(5):  # the new updater keeps a background process busy
            ts = base + timedelta(hours=1, minutes=12 + 10 * k)
            r.world.pending_metrics += [Metric("proc_cpu_pct:xyzupdater.exe", 6.1, ts), Metric("proc_mem_mb:xyzupdater.exe", 210.0, ts)]
        reboot = base + timedelta(hours=1, minutes=45)
        r.event(reboot, "Microsoft-Windows-Diagnostics-Performance", 100, "boot", "Boot completed in 41 s", "boot")
        r.world.pending_metrics.append(Metric("boot_duration_s", 41.0, reboot))
        r.snap(base + timedelta(hours=2), "light")      # problem noticed ~15:00
    else:
        r.snap(t0 + timedelta(minutes=30), "light")
    return svc


def demo_problem_time(base: datetime) -> datetime:
    return base + timedelta(hours=2)
