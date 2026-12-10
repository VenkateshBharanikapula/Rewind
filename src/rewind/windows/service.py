"""Optional Windows Service wrapper around the monitor worker (requires pywin32).

Install (elevated prompt):   python -m rewind.windows.service install
Start:                       python -m rewind.windows.service start
Remove:                      python -m rewind.windows.service remove
The same MonitorWorker runs whether launched as a service, from the tray, or `rewind monitor`.
"""
from __future__ import annotations

import sys
import threading

try:  # pragma: no cover - Windows only
    import servicemanager
    import win32service
    import win32serviceutil

    class RewindService(win32serviceutil.ServiceFramework):
        _svc_name_ = "RewindMonitor"
        _svc_display_name_ = "Rewind Monitor"
        _svc_description_ = "Records meaningful changes to this PC so they can be investigated later."

        def __init__(self, args):
            super().__init__(args)
            self._stop_evt = threading.Event()

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            self._stop_evt.set()

        def SvcDoRun(self):
            from rewind.core import paths
            from rewind.core.logging_setup import setup_logging
            from rewind.monitor.worker import MonitorWorker
            from rewind.services.facade import RewindService as Facade

            setup_logging(paths.log_dir())
            servicemanager.LogInfoMsg("Rewind monitor starting")
            MonitorWorker(Facade(), self._stop_evt).run()

    HAVE_PYWIN32 = True
except ImportError:
    HAVE_PYWIN32 = False


def main() -> int:
    if not HAVE_PYWIN32:
        print("pywin32 is required for service support: pip install pywin32", file=sys.stderr)
        return 2
    win32serviceutil.HandleCommandLine(RewindService)  # type: ignore[name-defined]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
