"""Live hardware sampling for the My PC screens (psutil + optional nvidia-smi). Runs off the UI thread.

Temperatures: Windows exposes no reliable CPU temperature without a vendor driver, so it is reported as None
(the UI then shows load instead) rather than inventing a value. NVIDIA GPU data comes from nvidia-smi if present.
"""
from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field

log = logging.getLogger("rewind.hardware")
HISTORY = 90


@dataclass
class Live:
    cpu_pct: float = 0.0
    cpu_per_core: list[float] = field(default_factory=list)
    cpu_mhz: float | None = None
    cpu_temp_c: float | None = None
    mem_pct: float = 0.0
    mem_used: int = 0
    mem_total: int = 0
    mem_available: int = 0
    gpu_name: str = ""
    gpu_pct: float | None = None
    gpu_temp_c: float | None = None
    gpu_mem_pct: float | None = None
    gpu_clock_mhz: float | None = None
    disk_pct: float = 0.0
    disk_used: int = 0
    disk_total: int = 0
    disk_read_bps: float = 0.0
    disk_write_bps: float = 0.0
    disk_busy_pct: float = 0.0
    net_up_bps: float = 0.0
    net_down_bps: float = 0.0
    net_sent_total: int = 0
    net_recv_total: int = 0
    net_sent_hour: int = 0
    net_recv_hour: int = 0
    stamp: float = 0.0


@dataclass
class StaticInfo:
    hostname: str = platform.node()
    username: str = ""
    cpu_name: str = ""
    cores: int = 0
    logical: int = 0
    base_mhz: float | None = None
    sockets: int = 1
    ram_desc: str = ""
    ram_speed: str = ""
    gpu_name: str = ""
    gpu_driver: str = ""
    disks: list[str] = field(default_factory=list)
    adapters: list[str] = field(default_factory=list)


def _nvidia_smi() -> dict | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,clocks.gr,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, timeout=3, shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if out.returncode != 0:
            return None
        parts = [x.strip() for x in out.stdout.decode("utf-8", "replace").splitlines()[0].split(",")]
        return {"name": parts[0], "temp": float(parts[1]), "util": float(parts[2]), "mem_used": float(parts[3]),
                "mem_total": float(parts[4]), "clock": float(parts[5]), "driver": parts[6]}
    except Exception:
        return None


class HardwareSampler:
    def __init__(self, interval: float = 1.0):
        self.interval = interval
        self.live = Live()
        self.static = StaticInfo()
        self.cpu_hist: deque[float] = deque(maxlen=HISTORY)
        self.mem_hist: deque[float] = deque(maxlen=HISTORY)
        self.gpu_hist: deque[float] = deque(maxlen=HISTORY)
        self.disk_hist: deque[float] = deque(maxlen=HISTORY)
        self.net_down_hist: deque[float] = deque(maxlen=HISTORY)
        self.net_up_hist: deque[float] = deque(maxlen=HISTORY)
        self._net_window: deque[tuple[float, int, int]] = deque()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_net = self._last_disk = None
        self.demand: set[str] = set()   # what the visible screen needs: gpu | temp | procs (expensive probes run only on demand)
        self.paused = False             # True while the window is hidden/minimised: no sampling at all
        self.top_procs: list[tuple[str, float, float]] = []
        self._proc_cache: dict = {}
        self.selected_disk: str | None = None
        self.selected_adapter: str | None = None

    # ---------------------------------------------------------------- control
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        threading.Thread(target=self._load_static, daemon=True, name="hw-static").start()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="hw-sampler")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    # ----------------------------------------------------------------- static
    def _load_static(self) -> None:
        import psutil

        s = self.static
        try:
            s.username = os.environ.get("USERNAME") or os.environ.get("USER") or ""
            s.cores = psutil.cpu_count(logical=False) or 0
            s.logical = psutil.cpu_count(logical=True) or 0
            f = psutil.cpu_freq()
            s.base_mhz = f.max if f and f.max else None
            s.cpu_name = platform.processor()
            if sys.platform == "win32":
                from rewind.windows.registry import WinRegistry, read_values_safe

                cpu = read_values_safe(WinRegistry(), "HKLM", r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") or {}
                s.cpu_name = " ".join(str(cpu.get("ProcessorNameString", s.cpu_name)).split())
                self._load_windows_static(s)
            ng = _nvidia_smi()
            if ng:
                s.gpu_name, s.gpu_driver = ng["name"], ng["driver"]
            s.adapters = [n for n in psutil.net_if_stats()]
            s.disks = [p.mountpoint.rstrip("\\/") or p.mountpoint for p in psutil.disk_partitions(all=False)
                       if "cdrom" not in p.opts.lower()]
            s.ram_desc = f"{round(psutil.virtual_memory().total / 2**30)} GB" + (f" {s.ram_speed}" if s.ram_speed else "")
        except Exception:
            log.exception("static hardware info failed")

    @staticmethod
    def _load_windows_static(s: StaticInfo) -> None:
        from rewind.windows.powershell import run_powershell_json

        try:
            mem = run_powershell_json(
                "Get-CimInstance Win32_PhysicalMemory | Select-Object Speed,ConfiguredClockSpeed,SMBIOSMemoryType | ConvertTo-Json -Compress", 15)
            if mem:
                t = {26: "DDR4", 34: "DDR5", 24: "DDR3"}.get(int(mem[0].get("SMBIOSMemoryType") or 0), "DDR")
                s.ram_speed = f"{t}-{int(mem[0].get('ConfiguredClockSpeed') or mem[0].get('Speed') or 0)}"
            if not s.gpu_name:
                gpu = run_powershell_json("Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | ConvertTo-Json -Compress", 15)
                if gpu:
                    s.gpu_name, s.gpu_driver = str(gpu[0].get("Name", "")), str(gpu[0].get("DriverVersion", ""))
            sockets = run_powershell_json("Get-CimInstance Win32_Processor | Measure-Object | Select-Object Count | ConvertTo-Json -Compress", 15)
            if sockets:
                s.sockets = int(sockets[0].get("Count") or 1)
        except Exception:
            log.warning("windows static info unavailable", exc_info=True)

    # ------------------------------------------------------------------- loop
    def _loop(self) -> None:
        import psutil

        psutil.cpu_percent(None, percpu=True)
        gpu_tick = 0
        temp_tick = 0
        while not self._stop.is_set():
            if self.paused:
                self._stop.wait(0.5)
                continue
            t0 = time.time()
            try:
                self._sample(psutil, gpu_tick % 3 == 0 and "gpu" in self.demand)
            except Exception:
                log.exception("sample failed")
            if gpu_tick % 3 == 0 and "procs" in self.demand:
                try:
                    self._sample_procs(psutil)
                except Exception:
                    log.debug("process sampling failed", exc_info=True)
            gpu_tick += 1
            if sys.platform == "win32" and temp_tick % 10 == 0 and "temp" in self.demand:
                t = cpu_temperature_windows()
                if t is not None:
                    self.live.cpu_temp_c = t
            temp_tick += 1
            self._stop.wait(max(0.1, self.interval - (time.time() - t0)))

    def _sample_procs(self, psutil) -> None:
        from rewind.collectors.windows.processes import top_processes

        ncpu = psutil.cpu_count() or 1
        alive, rows = set(), []
        for pr in psutil.process_iter(["pid", "name", "memory_info"]):
            pid = pr.info["pid"]
            alive.add(pid)
            cached = self._proc_cache.setdefault(pid, pr)
            try:
                cpu = cached.cpu_percent(None) / ncpu
                mem = (pr.info["memory_info"].rss if pr.info.get("memory_info") else 0) / 2**20
                rows.append((pr.info.get("name") or "", cpu, mem))
            except (psutil.Error, OSError):
                continue
        for pid in list(self._proc_cache):
            if pid not in alive:
                del self._proc_cache[pid]
        self.top_procs = top_processes(rows, 8)

    def _sample(self, psutil, poll_gpu: bool) -> None:
        lv = self.live
        per = psutil.cpu_percent(None, percpu=True)
        lv.cpu_per_core = per
        lv.cpu_pct = sum(per) / len(per) if per else 0.0
        f = psutil.cpu_freq()
        lv.cpu_mhz = f.current if f else None
        try:
            temps = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
            for entries in temps.values():
                if entries:
                    lv.cpu_temp_c = entries[0].current
                    break
        except Exception:
            lv.cpu_temp_c = None
        vm = psutil.virtual_memory()
        lv.mem_pct, lv.mem_used, lv.mem_total, lv.mem_available = vm.percent, vm.used, vm.total, vm.available
        if poll_gpu:
            ng = _nvidia_smi()
            if ng:
                lv.gpu_name, lv.gpu_pct, lv.gpu_temp_c = ng["name"], ng["util"], ng["temp"]
                lv.gpu_mem_pct = 100 * ng["mem_used"] / ng["mem_total"] if ng["mem_total"] else None
                lv.gpu_clock_mhz = ng["clock"]
        mount = self.selected_disk or (os.environ.get("SystemDrive", "C:") + "\\" if sys.platform == "win32" else "/")
        try:
            du = psutil.disk_usage(mount)
            lv.disk_pct, lv.disk_used, lv.disk_total = du.percent, du.used, du.total
        except OSError:
            pass
        now = time.time()
        io = psutil.disk_io_counters()
        if io and self._last_disk:
            dt = max(now - self._last_disk[0], 1e-3)
            lv.disk_read_bps = (io.read_bytes - self._last_disk[1]) / dt
            lv.disk_write_bps = (io.write_bytes - self._last_disk[2]) / dt
            busy = getattr(io, "busy_time", None)
            lv.disk_busy_pct = min(100.0, (lv.disk_read_bps + lv.disk_write_bps) / (500 * 2**20) * 100) if busy is None else 0.0
        if io:
            self._last_disk = (now, io.read_bytes, io.write_bytes)
        if self.selected_adapter:
            n = psutil.net_io_counters(pernic=True).get(self.selected_adapter)
        else:
            n = psutil.net_io_counters()
        if n:
            if self._last_net:
                dt = max(now - self._last_net[0], 1e-3)
                lv.net_up_bps = max(0.0, (n.bytes_sent - self._last_net[1]) / dt)
                lv.net_down_bps = max(0.0, (n.bytes_recv - self._last_net[2]) / dt)
            self._last_net = (now, n.bytes_sent, n.bytes_recv)
            lv.net_sent_total, lv.net_recv_total = n.bytes_sent, n.bytes_recv
            self._net_window.append((now, n.bytes_sent, n.bytes_recv))
            while self._net_window and now - self._net_window[0][0] > 3600:
                self._net_window.popleft()
            lv.net_sent_hour = n.bytes_sent - self._net_window[0][1]
            lv.net_recv_hour = n.bytes_recv - self._net_window[0][2]
        lv.stamp = now
        self.cpu_hist.append(lv.cpu_pct)
        self.mem_hist.append(lv.mem_pct)
        self.gpu_hist.append(lv.gpu_pct or 0.0)
        self.disk_hist.append(lv.disk_pct)
        self.net_down_hist.append(lv.net_down_bps)
        self.net_up_hist.append(lv.net_up_bps)


_TEMP_SCRIPT = (
    "$t=@(); "
    "try{ $t += Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor -ErrorAction Stop | "
    "Where-Object { $_.SensorType -eq 'Temperature' -and $_.Name -match 'CPU' } | ForEach-Object { [double]$_.Value } }catch{}; "
    "try{ $t += Get-CimInstance -Namespace root/OpenHardwareMonitor -ClassName Sensor -ErrorAction Stop | "
    "Where-Object { $_.SensorType -eq 'Temperature' -and $_.Name -match 'CPU' } | ForEach-Object { [double]$_.Value } }catch{}; "
    "if($t.Count -eq 0){ try{ $t += Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction Stop | "
    "ForEach-Object { ([double]$_.CurrentTemperature/10)-273.15 } }catch{} }; "
    "if($t.Count -gt 0){ ($t | Measure-Object -Maximum).Maximum } else { '' }"
)


def cpu_temperature_windows() -> float | None:
    """Best-effort CPU temperature: LibreHardwareMonitor/OpenHardwareMonitor WMI if running, else ACPI thermal zone.
    The ACPI zone is a motherboard sensor on many PCs, so it is labelled approximate in the UI."""
    try:
        from rewind.windows.powershell import run_powershell

        out = run_powershell(_TEMP_SCRIPT, timeout=10).strip()
        v = float(out) if out else None
        return v if v is not None and 5 < v < 125 else None
    except Exception:
        return None


def fmt_rate(bps: float) -> str:
    for unit, div in (("GB/s", 2**30), ("MB/s", 2**20), ("KB/s", 2**10)):
        if bps >= div:
            return f"{bps / div:.1f} {unit}"
    return f"{bps:.0f} B/s"


def fmt_bytes(n: float) -> str:
    for unit, div in (("TB", 2**40), ("GB", 2**30), ("MB", 2**20), ("KB", 2**10)):
        if n >= div:
            return f"{n / div:.2f} {unit}" if unit in ("GB", "TB") else f"{n / div:.0f} {unit}"
    return f"{n:.0f} B"
