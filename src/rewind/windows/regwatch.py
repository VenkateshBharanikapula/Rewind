"""Registry change notifications (RegNotifyChangeKeyValue) used to trigger event-driven snapshots.

Notifications are a hint, never the source of truth: periodic reconciliation still runs.
"""
from __future__ import annotations

import sys
import threading
from typing import Callable

WATCHED = [
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SYSTEM\CurrentControlSet\Services"),
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
    ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
    ("HKLM", r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"),
]


class RegistryWatcher(threading.Thread):
    def __init__(self, hive: str, path: str, callback: Callable[[], None], stop: threading.Event):
        super().__init__(daemon=True, name=f"regwatch-{path[-24:]}")
        self.hive, self.path, self.callback, self.stop = hive, path, callback, stop

    def run(self) -> None:  # pragma: no cover - Windows only
        import ctypes
        import winreg
        from ctypes import wintypes

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi32.RegNotifyChangeKeyValue.argtypes = [wintypes.HANDLE, wintypes.BOOL, wintypes.DWORD, wintypes.HANDLE, wintypes.BOOL]
        kernel32.CreateEventW.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        root = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}[self.hive]
        try:
            key = winreg.OpenKey(root, self.path, 0, winreg.KEY_NOTIFY)
        except OSError:
            return
        event = kernel32.CreateEventW(None, True, False, None)
        flags = 0x1 | 0x4  # REG_NOTIFY_CHANGE_NAME | REG_NOTIFY_CHANGE_LAST_SET
        try:
            while not self.stop.is_set():
                if advapi32.RegNotifyChangeKeyValue(int(key), True, flags, event, True) != 0:
                    return
                while not self.stop.is_set():
                    if kernel32.WaitForSingleObject(event, 1000) == 0:  # WAIT_OBJECT_0
                        kernel32.ResetEvent(event)
                        self.callback()
                        break
        finally:
            kernel32.CloseHandle(event)
            key.Close()


def start_default_watchers(callback: Callable[[], None], stop: threading.Event) -> list[RegistryWatcher]:
    if sys.platform != "win32":
        return []
    watchers = [RegistryWatcher(h, p, callback, stop) for h, p in WATCHED]
    for w in watchers:
        w.start()
    return watchers
