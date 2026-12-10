"""Top resource-using processes (names only). Feeds the 'new background process' correlation factor.

Privacy: only process names and CPU/memory numbers are recorded - never command lines, window titles or contents.
Metrics are named `proc_cpu_pct:<name>` and `proc_mem_mb:<name>` for the top N processes by CPU.
"""
from __future__ import annotations

import time
from collections import defaultdict

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Metric

TOP_N = 8
IGNORED = {"system idle process", "idle", "system", "registry", "memory compression", "secure system"}


def top_processes(rows: list[tuple[str, float, float]], n: int = TOP_N) -> list[tuple[str, float, float]]:
    """rows = (name, cpu_pct, mem_mb) per process instance -> aggregated by name, top n by CPU."""
    agg: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for name, cpu, mem in rows:
        key = (name or "").strip()
        if not key or key.lower() in IGNORED:
            continue
        agg[key][0] += cpu
        agg[key][1] += mem
    ordered = sorted(agg.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0].lower()))
    return [(k, v[0], v[1]) for k, v in ordered[:n]]


class ProcessCollector(Collector):
    name = "processes"
    version = "1"
    tier = "light"
    entity_types = ()
    source = "psutil"
    required = False

    def available(self):
        try:
            import psutil  # noqa: F401
        except ImportError:
            return False, "psutil not installed"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        import psutil

        r = self.new_result()
        procs = list(psutil.process_iter(["name", "memory_info"]))
        for p in procs:
            try:
                p.cpu_percent(None)
            except (psutil.Error, OSError):
                pass
        time.sleep(1.0)
        rows, denied = [], 0
        ncpu = psutil.cpu_count() or 1
        for p in procs:
            try:
                cpu = p.cpu_percent(None) / ncpu
                mem = (p.info.get("memory_info").rss if p.info.get("memory_info") else 0) / 2**20
                rows.append((p.info.get("name") or "", cpu, mem))
            except (psutil.Error, OSError):
                denied += 1
        for name, cpu, mem in top_processes(rows):
            r.metrics.append(Metric(f"proc_cpu_pct:{name}", round(cpu, 2)))
            r.metrics.append(Metric(f"proc_mem_mb:{name}", round(mem, 1)))
        if denied:
            r.warnings.append(f"{denied} process(es) were not readable")
        return r
