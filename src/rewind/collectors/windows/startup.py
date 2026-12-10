"""Startup entries: Run/RunOnce keys and Startup folders, with enabled/disabled state."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, Item
from rewind.normalization.normalizers import clean_str, extract_executable
from rewind.windows.registry import RegistryKeyNotFound, RegistryReader, read_values_safe

RUN = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
RUN_ONCE = r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce"
WOW_RUN = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
APPROVED32 = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32"
APPROVED_FOLDER = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"
LOCATIONS = (
    ("HKLM", RUN, "HKLM Run"), ("HKLM", RUN_ONCE, "HKLM RunOnce"), ("HKLM", WOW_RUN, "HKLM Run (x86)"),
    ("HKCU", RUN, "HKCU Run"), ("HKCU", RUN_ONCE, "HKCU RunOnce"),
)


def approved_state(blob) -> str:
    """StartupApproved binary: first byte even (02/06) = enabled, odd (03) = disabled."""
    if isinstance(blob, (bytes, bytearray)) and blob:
        return "enabled" if blob[0] % 2 == 0 else "disabled"
    return "enabled"


def build_registry_entry(location: str, name: str, command: str, state: str) -> Item:
    return Item("startup", f"{location}:{name}", name, {
        "name": name, "location": location, "command": clean_str(command),
        "executable": extract_executable(command), "state": state, "kind": "registry",
    })


def build_folder_entry(folder_label: str, filename: str, full_path: str) -> Item:
    return Item("startup", f"{folder_label}:{filename}", Path(filename).stem, {
        "name": Path(filename).stem, "location": folder_label, "command": full_path,
        "executable": full_path, "state": "enabled", "kind": "folder", "filename": filename,
    })


def startup_folders() -> list[tuple[str, str]]:
    out = []
    appdata, progdata = os.environ.get("APPDATA"), os.environ.get("PROGRAMDATA")
    if appdata:
        out.append(("User Startup folder", os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup")))
    if progdata:
        out.append(("All Users Startup folder", os.path.join(progdata, r"Microsoft\Windows\Start Menu\Programs\StartUp")))
    return out


class StartupCollector(Collector):
    name = "startup"
    version = "1"
    tier = "full"
    entity_types = ("startup",)
    source = "registry+filesystem"

    def __init__(self, reader: RegistryReader | None = None, folders: list[tuple[str, str]] | None = None):
        self.reader = reader
        self.folders = folders

    def available(self):
        if self.reader is None and sys.platform != "win32":
            return False, "Windows only"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        from rewind.collectors.windows.os_hw import _default_reader

        r = self.new_result()
        reader = self.reader or _default_reader()
        for hive, path, label in LOCATIONS:
            ctx.check_cancelled()
            try:
                vals = reader.values(hive, path)
            except RegistryKeyNotFound:
                continue
            except PermissionError:
                r.warnings.append(f"{label}: access denied")
                r.status = "partial"
                continue
            approved = read_values_safe(reader, hive, APPROVED32 if "x86" in label else APPROVED) or {}
            for name, command in vals.items():
                if not name:
                    continue
                state = approved_state(approved.get(name)) if "RunOnce" not in label else "enabled"
                r.items.append(build_registry_entry(label, name, str(command), state))
        for label, folder in (self.folders if self.folders is not None else startup_folders()):
            try:
                for entry in sorted(os.listdir(folder)):
                    if entry.lower() == "desktop.ini":
                        continue
                    item = build_folder_entry(label, entry, os.path.join(folder, entry))
                    approved = read_values_safe(reader, "HKLM" if label.startswith("All Users") else "HKCU", APPROVED_FOLDER) or {}
                    state = approved_state(approved.get(entry))
                    r.items.append(Item(item.entity_type, item.natural_key, item.display_name, {**item.attrs, "state": state}))
            except FileNotFoundError:
                continue
            except PermissionError:
                r.warnings.append(f"{label}: access denied")
                r.status = "partial"
        return r
