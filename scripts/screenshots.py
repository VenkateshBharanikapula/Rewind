"""Capture screenshots of every screen in every theme/size (needs PySide6). Offscreen: nothing flashes on your desktop.

    python scripts/screenshots.py [--out docs/screenshots] [--themes dark,light] [--sizes 1600x900,1100x720] [--real] [--accent Emerald]

Uses the simulated "demo-slowdown" history by default so the pictures contain data; --real uses your own database.
Also usable as a visual regression aid: re-run after a change and diff the folders.
"""
from __future__ import annotations

import argparse
import os
import tempfile
import time


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/screenshots")
    ap.add_argument("--themes", default="dark,light")
    ap.add_argument("--sizes", default="1600x900,1100x720")
    ap.add_argument("--accent", default="Emerald")
    ap.add_argument("--real", action="store_true")
    a = ap.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if not a.real:
        os.environ["REWIND_HOME"] = tempfile.mkdtemp(prefix="rewind-shots-")
    from PySide6.QtWidgets import QApplication

    from rewind.services.facade import RewindService
    from rewind.ui import aio, tokens as tk
    from rewind.ui.aio import Aio
    from rewind.ui.app import MainWindow, native_palette
    from rewind.ui.navmap import NAV_TITLES
    from rewind.ui.tooltips import TooltipEngine

    app = QApplication.instance() or QApplication([])
    if a.real:
        svc = RewindService(busy_ms=1500)
    else:
        from rewind.simulation.scenarios import run_scenario
        svc = run_scenario("demo-slowdown", os.path.join(os.environ["REWIND_HOME"], "shots.db"))
    Aio.init(svc)
    os.makedirs(a.out, exist_ok=True)

    def pump(sec=6.0):
        end = time.time() + sec
        while time.time() < end:
            app.processEvents()
            if not aio._LIVE:
                break
            time.sleep(0.003)
        for _ in range(8):
            app.processEvents()

    n = 0
    for theme in a.themes.split(","):
        for size in a.sizes.split(","):
            w, h = (int(x) for x in size.split("x"))
            tk.set_scale(100, 1080)
            tk.set_theme(theme, a.accent, True)
            app.setPalette(native_palette())
            app.setStyleSheet(tk.stylesheet())
            svc.settings.theme_mode, svc.settings.accent = theme, a.accent
            win = MainWindow(svc, app, TooltipEngine())
            win.resize(w, h)
            win.show()
            pump()
            for key in NAV_TITLES:
                win.go(key)
                pump()
                path = os.path.join(a.out, f"{theme}-{size}-{key}.png")
                win.grab().save(path)
                n += 1
            win.sampler.stop()
            win.deleteLater()
            app.processEvents()
    print(f"saved {n} screenshots to {a.out}")
    os._exit(0)


if __name__ == "__main__":
    main()
