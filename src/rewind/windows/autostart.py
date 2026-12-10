"""Optional: start the Rewind monitor at sign-in (per-user Run key) and launch it detached on demand."""
from __future__ import annotations

import os
import subprocess
import sys

from rewind.windows.registry import RegistryReader, RegistryWriter, read_values_safe

RUN = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
NAME = "RewindMonitor"


def monitor_command() -> list[str]:
    exe = sys.executable
    if getattr(sys, "frozen", False):  # PyInstaller build: the cli exe sits next to the GUI exe
        cli = os.path.join(os.path.dirname(exe), "..", "rewind-cli", "rewind-cli.exe")
        return [os.path.normpath(cli) if os.path.exists(cli) else exe, "monitor"]
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return [pyw if os.path.exists(pyw) else exe, "-m", "rewind", "monitor"]


def _quote(cmd: list[str]) -> str:
    return " ".join(f'"{c}"' if " " in c else c for c in cmd)


def is_enabled(reader: RegistryReader) -> bool:
    return NAME in (read_values_safe(reader, "HKCU", RUN) or {})


def enable(writer: RegistryWriter, reader: RegistryReader, cmd: list[str] | None = None) -> None:
    value = _quote(cmd or monitor_command())
    # REG_SZ is the correct type for Run values; keep the writer interface binary-only by using the helper below.
    if hasattr(writer, "set_string"):
        writer.set_string("HKCU", RUN, NAME, value)  # type: ignore[attr-defined]
    else:  # in-memory test double
        writer.tree.setdefault(("HKCU", RUN.lower()), {})[NAME] = value  # type: ignore[attr-defined]


def disable(writer: RegistryWriter) -> None:
    writer.delete_value("HKCU", RUN, NAME)


def start_detached(cmd: list[str] | None = None) -> int:
    """Launch the monitor as an independent background process (no console, survives the GUI)."""
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    p = subprocess.Popen(cmd or monitor_command(), shell=False, creationflags=flags, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p.pid
