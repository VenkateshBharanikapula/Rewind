"""GUI responsiveness benchmark. Run it on the machine you care about (needs PySide6):

    set PYTHONPATH=src            (PowerShell: $env:PYTHONPATH="src")
    python scripts/gui_bench.py [--real] [--out docs/perf/gui-results.json]

By default it uses the simulated history and the offscreen Qt platform (no window flashes); --real uses your real database and
shows the window. Measured: startup, per-screen cold/warm navigation (time the GUI thread is blocked), time-to-data,
theme switch, background snapshot, GUI-thread stalls during background work, memory and idle CPU (visible vs hidden).
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    if not a.real:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["REWIND_HOME"] = tempfile.mkdtemp(prefix="rewind-bench-")
    os.environ["REWIND_PROFILE"] = "1"
    import psutil
    from PySide6.QtWidgets import QApplication

    t_import = time.perf_counter()
    from rewind.services.facade import RewindService
    from rewind.ui import aio, tokens as tk
    from rewind.ui.app import MainWindow, native_palette
    from rewind.ui.aio import Aio
    from rewind.ui.navmap import NAV_TITLES
    from rewind.ui.profiling import StallWatchdog
    from rewind.ui.tooltips import TooltipEngine
    imports_ms = (time.perf_counter() - t_import) * 1000

    proc = psutil.Process()
    app = QApplication.instance() or QApplication([])

    def pump(seconds=6.0):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            if not aio._LIVE:
                break
            time.sleep(0.002)
        for _ in range(3):
            app.processEvents()

    if a.real:
        svc = RewindService(busy_ms=1500)
    else:
        from rewind.simulation.scenarios import run_scenario
        svc = run_scenario("demo-slowdown", os.path.join(os.environ["REWIND_HOME"], "bench.db"))
    Aio.init(svc)
    rss0 = proc.memory_info().rss / 1e6
    tk.set_scale(svc.settings.ui_scale, 1080)
    tk.set_theme(svc.settings.theme_mode, svc.settings.accent, True)
    app.setPalette(native_palette())
    app.setStyleSheet(tk.stylesheet())
    res: dict = {"imports_ms": imports_ms}

    t0 = time.perf_counter()
    win = MainWindow(svc, app, TooltipEngine())
    win.resize(1500, 900)
    win.show()
    res["window_construct_ms"] = (time.perf_counter() - t0) * 1000
    pump()
    res["startup_to_first_data_ms"] = (time.perf_counter() - t0) * 1000
    watchdog = StallWatchdog(lambda: win.current_key, threshold_ms=60)
    watchdog.start()

    nav = {}
    for key in NAV_TITLES:
        t = time.perf_counter()
        win.go(key)
        cold = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        pump()
        data = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        win.go(key)
        warm = (time.perf_counter() - t) * 1000
        pump()
        nav[key] = {"cold_gui_blocked_ms": round(cold, 1), "time_to_data_ms": round(data, 1), "warm_gui_blocked_ms": round(warm, 1)}
    res["navigation"] = nav

    t = time.perf_counter()
    win._set_theme_mode("light" if tk.MODE == "dark" else "dark")
    pump()
    res["theme_switch_ms"] = (time.perf_counter() - t) * 1000

    from rewind.ui.background import snapshot_in_background
    done = {}
    t = time.perf_counter()
    snapshot_in_background(svc, "full", lambda out, err: done.update(out=out, err=err, ms=(time.perf_counter() - t) * 1000))
    max_gap, last = 0.0, time.perf_counter()
    while not done and time.perf_counter() - t < 120:      # the GUI must keep spinning while the snapshot runs
        app.processEvents()
        now = time.perf_counter()
        max_gap, last = max(max_gap, (now - last) * 1000), now
        time.sleep(0.002)
    res["snapshot_background_ms"] = done.get("ms")
    res["snapshot_max_event_loop_gap_ms"] = max_gap
    res["snapshot_error"] = str(done.get("err")) if done.get("err") else None

    win.go("mypc")
    pump()
    for label, visible in (("idle_cpu_pct_visible", True), ("idle_cpu_pct_hidden", False)):
        if not visible:
            win.hide()
        proc.cpu_percent(None)
        end = time.time() + 4
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)
        res[label] = proc.cpu_percent(None)
    res["rss_start_mb"], res["rss_end_mb"] = rss0, proc.memory_info().rss / 1e6
    res["gui_thread_stalls_over_60ms"] = [(round(ms), ctx) for ms, ctx in watchdog.stalls]
    watchdog.stop()

    print(f"\nimports {res['imports_ms']:.0f} ms | window construct {res['window_construct_ms']:.0f} ms | startup to first data "
          f"{res['startup_to_first_data_ms']:.0f} ms | theme switch {res['theme_switch_ms']:.0f} ms")
    print(f"{'screen':<14}{'cold (GUI blocked)':>20}{'time to data':>15}{'warm (GUI blocked)':>20}")
    for k, v in nav.items():
        print(f"{k:<14}{v['cold_gui_blocked_ms']:>17.1f} ms{v['time_to_data_ms']:>12.1f} ms{v['warm_gui_blocked_ms']:>17.1f} ms")
    print(f"\nbackground snapshot {res['snapshot_background_ms']:.0f} ms; longest event-loop gap while it ran {res['snapshot_max_event_loop_gap_ms']:.1f} ms")
    print(f"idle CPU visible {res['idle_cpu_pct_visible']:.1f}% / hidden {res['idle_cpu_pct_hidden']:.1f}%; memory {res['rss_start_mb']:.0f} -> {res['rss_end_mb']:.0f} MB")
    print(f"GUI-thread stalls > 60 ms: {res['gui_thread_stalls_over_60ms'] or 'none'}")
    if a.out:
        json.dump(res, open(a.out, "w"), indent=2)
    win.sampler.stop()
    os._exit(0)


if __name__ == "__main__":
    main()
