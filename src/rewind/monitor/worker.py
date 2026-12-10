"""Background monitoring worker: scheduled light/full snapshots, event-triggered snapshots, retention."""
from __future__ import annotations

import logging
import os
import sys
import threading
import time

from dataclasses import fields

from rewind.config.settings import Settings
from rewind.core import paths
from rewind.core.clock import iso, utcnow
from rewind.services.facade import RewindService

log = logging.getLogger("rewind.monitor")


class SingleInstanceLock:
    """Cross-platform advisory lock so only one monitor writes at a time."""

    def __init__(self, path=None):
        self.path = path or paths.lock_path()
        self._fh = None

    def acquire(self) -> bool:
        self._fh = open(self.path, "a+")
        try:
            if sys.platform == "win32":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._fh.close()
            self._fh = None
            return False
        return True

    def release(self) -> None:
        if self._fh:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    self._fh.seek(0)
                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            finally:
                self._fh.close()
                self._fh = None


class Scheduler:
    """Decides what is due. Wall-clock based so a sleep/resume gap triggers a fresh full snapshot."""

    def __init__(self, light_s: float, full_s: float, resume_gap_s: float = 0):
        self.light_s, self.full_s = light_s, full_s
        self.resume_gap_s = resume_gap_s or max(light_s * 3, 180)
        self.last_light = self.last_full = self.last_tick = None

    def due(self, now: float, event_pending: bool = False) -> str | None:
        resumed = self.last_tick is not None and now - self.last_tick > self.resume_gap_s
        self.last_tick = now
        if self.last_full is None or resumed or now - self.last_full >= self.full_s:
            return "full"
        if event_pending:
            return "event"
        if self.last_light is None or now - self.last_light >= self.light_s:
            return "light"
        return None

    def mark(self, kind: str, now: float) -> None:
        if kind == "full":
            self.last_full = self.last_light = now
        elif kind == "light":
            self.last_light = now


class MonitorWorker:
    def __init__(self, service: RewindService, stop: threading.Event | None = None):
        self.svc = service
        self.stop = stop or threading.Event()
        s = service.settings
        self.scheduler = Scheduler(s.light_interval_minutes * 60, s.full_interval_minutes * 60)
        self._trigger = threading.Event()
        self._last_trigger = 0.0
        self._last_retention = 0.0
        self._cfg_mtime = self._mtime()

    @staticmethod
    def _mtime() -> float:
        try:
            return paths.config_path().stat().st_mtime
        except OSError:
            return 0.0

    def reload_settings(self) -> bool:
        """Pick up changes made in the Settings screen without restarting the monitor. Returns True if reloaded."""
        m = self._mtime()
        if m == self._cfg_mtime:
            return False
        self._cfg_mtime = m
        new = Settings.load()
        for f in fields(Settings):
            setattr(self.svc.settings, f.name, getattr(new, f.name))
        sc = self.scheduler
        sc.light_s, sc.full_s = new.light_interval_minutes * 60, new.full_interval_minutes * 60
        sc.resume_gap_s = max(sc.light_s * 3, 180)
        log.info("settings reloaded (light %ss, full %ss)", sc.light_s, sc.full_s)
        return True

    def notify_change(self) -> None:
        """Called by registry watchers; debounced in the loop. Ignored when the setting is off."""
        if not self.svc.settings.event_triggers:
            return
        self._last_trigger = time.monotonic()
        self._trigger.set()

    def _start_watchers(self) -> None:
        if sys.platform != "win32" or not self.svc.settings.event_triggers:
            return
        try:
            from rewind.windows.regwatch import start_default_watchers

            start_default_watchers(self.notify_change, self.stop)
            log.info("registry watchers started")
        except Exception:
            log.exception("could not start registry watchers; falling back to polling only")

    def run(self) -> None:
        log.info("monitor started (pid %s)", os.getpid())
        self._start_watchers()
        while not self.stop.is_set():
            self.reload_settings()
            now = time.time()
            pending = self._trigger.is_set() and (time.monotonic() - self._last_trigger) >= 15  # debounce
            kind = self.scheduler.due(now, pending)
            if kind:
                if kind == "event":
                    self._trigger.clear()
                try:
                    out = self.svc.take_snapshot(kind, trigger="monitor")
                    self.scheduler.mark(kind, now)
                    log.info("snapshot %s done: %s, %d change(s)", out.snapshot_id, out.status, len(out.changes))
                except Exception:  # a failed cycle must never kill the monitor
                    log.exception("snapshot cycle failed")
                    self.scheduler.mark(kind, now)  # avoid a hot retry loop
            try:
                self.svc.repo.set_meta("monitor_heartbeat", iso(utcnow()))
                if time.time() - self._last_retention > 86400:
                    self.svc.run_retention()
                    self._last_retention = time.time()
            except Exception:
                log.exception("housekeeping failed")
            self.stop.wait(5)
        log.info("monitor stopped")
