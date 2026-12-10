"""Backend latency benchmark: every call the GUI makes, on a realistic synthetic history.

    PYTHONPATH=src python scripts/bench_backend.py [--out results.json] [--snapshots 240]

Reports best-of-3 wall time and SQL statement count per call. Anything above ~50 ms must never run on the GUI thread.
Runs on any OS (uses the simulator), so numbers are comparable before/after changes.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import tempfile
import time
from datetime import timedelta

from rewind.config.settings import Settings
from rewind.core.clock import ManualClock, utcnow
from rewind.domain.models import EventRecord, Metric
from rewind.services.facade import RewindService
from rewind.simulation.world import World, simulated_collectors
from rewind.snapshots.engine import SnapshotEngine

PROCS = [f"proc{i:03d}.exe" for i in range(90)]
COUNT = None


def build(path: str, snapshots: int, seed: int = 7):
    rnd = random.Random(seed)
    world = World(app_count=400)
    for i in range(300):
        world.add_service(f"Svc{i:03d}", f"Service {i:03d}", rnd.choice(["automatic", "manual", "disabled"]), rf"C:\Windows\System32\svc{i}.exe")
    for i in range(150):
        world.set_driver(f"Device {i:03d}", f"1.{i % 9}.{i % 30}", "Vendor")
    for i in range(200):
        world.add_task(f"Task{i:03d}", rf"C:\Tasks\t{i}.exe", ["Daily"])
    svc = RewindService(path, Settings(), simulation=True, collectors=simulated_collectors(world))
    svc.repo.set_meta("simulation", "1")
    start = utcnow() - timedelta(days=30)
    clock = ManualClock(start)
    eng = SnapshotEngine(svc.repo, svc.collectors, clock=clock, timeout_s=30)
    step = timedelta(days=30) / snapshots
    for n in range(snapshots):
        clock.set(start + step * n)
        for k in range(rnd.randint(0, 3)):
            r = rnd.random()
            apps = [key for (t, key) in world.items if t == "application"]
            if r < 0.5 and apps:
                world.update_app(world.items[("application", rnd.choice(apps))].display_name, f"{rnd.randint(1, 9)}.{rnd.randint(0, 99)}")
            elif r < 0.7:
                world.install_app(f"Installed App {n}-{k}", "1.0", "Vendor")
            elif r < 0.85:
                world.add_startup(f"Startup {n}-{k}", rf"C:\x\s{n}.exe")
            else:
                world.add_service(f"New{n}{k}", "New service", "automatic", rf"C:\n\{n}.exe")
        for k in range(2):
            ts = clock() + timedelta(minutes=10 * k)
            world.pending_metrics += [Metric("cpu_usage_pct", rnd.uniform(2, 12), ts), Metric("mem_used_pct", rnd.uniform(40, 60), ts),
                                      Metric("disk_used_gb:C:", 180 + n * 0.1, ts)]
            for p in rnd.sample(PROCS, 8):
                world.pending_metrics += [Metric(f"proc_cpu_pct:{p}", rnd.uniform(0, 9), ts), Metric(f"proc_mem_mb:{p}", rnd.uniform(20, 400), ts)]
        if n % 20 == 0:
            world.pending_events.append(EventRecord(clock(), "Diagnostics", 100, "boot", "Boot", "boot"))
            world.pending_metrics.append(Metric("boot_duration_s", rnd.uniform(24, 45), clock()))
        eng.take("full")
    return svc, world, clock


class Counter:
    def __init__(self, conn):
        self.n = 0
        conn.set_trace_callback(self._cb)

    def _cb(self, _sql):
        self.n += 1


def timeit(fn, runs: int = 3):
    best, stmts = 1e9, 0
    for _ in range(runs):
        before = COUNT.n
        t0 = time.perf_counter()
        fn()
        dt = (time.perf_counter() - t0) * 1000
        if dt < best:
            best, stmts = dt, COUNT.n - before
    return best, stmts


def main() -> None:
    global COUNT
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--snapshots", type=int, default=240)
    a = ap.parse_args()
    path = os.path.join(tempfile.mkdtemp(), "bench.db")
    t0 = time.perf_counter()
    svc, world, clock = build(path, a.snapshots)
    build_s = time.perf_counter() - t0
    COUNT = Counter(svc.conn)
    snaps = sorted(svc.snapshots(1000), key=lambda s: s["id"])
    problem = utcnow() - timedelta(days=3)
    cases = {
        "status()": lambda: svc.status(), "hub_stats()": lambda: svc.hub_stats(),
        "what_changed(7d)": lambda: svc.what_changed("7d"), "timeline(7d)": lambda: svc.timeline("7d"),
        "timeline(30d)": lambda: svc.timeline("30d"),
        "entities(application)": lambda: svc.entities("application"), "entities(service)": lambda: svc.entities("service"),
        "entity_history(app)": lambda: svc.entity_history("application", svc.entities("application")[5]["key"]),
        "snapshots(300)": lambda: svc.snapshots(300), "snapshot_state(latest)": lambda: svc.snapshot_state(snaps[-1]["id"]),
        "compare_snapshots(first,last)": lambda: svc.compare_snapshots(snaps[0]["id"], snaps[-1]["id"]),
        "search('update')": lambda: svc.search("update"), "boot_analysis()": lambda: svc.boot_analysis(90),
        "health_series(30d)": lambda: svc.health_series("30d"), "storage_report(7d)": lambda: svc.storage_report("C:", "7d"),
        "investigate(slow_pc,3d ago)": lambda: svc.investigate("slow_pc", problem, 240, save=False),
    }
    rows = {name: timeit(fn) for name, fn in cases.items()}
    eng = SnapshotEngine(svc.repo, svc.collectors, clock=clock, timeout_s=30)
    times = []
    for _ in range(5):
        clock.advance(minutes=30)
        t = time.perf_counter()
        eng.take("full")
        times.append((time.perf_counter() - t) * 1000)
    rows["take_snapshot(full, ~1500 items)"] = (statistics.median(times), 0)
    info = svc.db_info()
    print(f"history: {a.snapshots} snapshots over 30 days, {info['counts']['changes']} changes, {info['counts']['system_metrics']} metrics, "
          f"{info['size_bytes'] / 1e6:.1f} MB (built in {build_s:.1f}s)\n")
    print(f"{'call':<36}{'ms':>9}{'SQL stmts':>11}   gui-thread safe?")
    for name, (ms, n) in rows.items():
        print(f"{name:<36}{ms:>9.1f}{n:>11}   " + ("yes" if ms < 50 else "borderline" if ms < 120 else "NO - must be async"))
    if a.out:
        json.dump({k: {"ms": round(v[0], 2), "sql": v[1]} for k, v in rows.items()} | {"_db_mb": round(info["size_bytes"] / 1e6, 1)}, open(a.out, "w"), indent=2)


if __name__ == "__main__":
    main()
