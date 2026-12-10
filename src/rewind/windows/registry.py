"""Registry access behind a small interface so collectors are testable on any OS."""
from __future__ import annotations

import re
import sys
from typing import Any, Protocol

_BAD = re.compile(r"(\.\.\\|[\x00-\x1f])")
HIVES = ("HKLM", "HKCU")


class RegistryKeyNotFound(KeyError):
    pass


class RegistryReader(Protocol):
    def subkeys(self, hive: str, path: str) -> list[str]: ...
    def values(self, hive: str, path: str) -> dict[str, Any]: ...


def validate_registry_path(hive: str, path: str) -> None:
    if hive not in HIVES:
        raise ValueError(f"unsupported hive {hive!r}")
    if _BAD.search(path):
        raise ValueError(f"invalid registry path {path!r}")


class WinRegistry:
    """Read-only access through the standard-library winreg module."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WinRegistry is only available on Windows")
        import winreg

        self._w = winreg
        self._hives = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}

    def _open(self, hive: str, path: str):
        validate_registry_path(hive, path)
        try:
            return self._w.OpenKey(self._hives[hive], path, 0, self._w.KEY_READ)
        except FileNotFoundError as exc:
            raise RegistryKeyNotFound(f"{hive}\\{path}") from exc

    def subkeys(self, hive: str, path: str) -> list[str]:
        with self._open(hive, path) as key:
            out, i = [], 0
            while True:
                try:
                    out.append(self._w.EnumKey(key, i))
                except OSError:
                    return out
                i += 1

    def values(self, hive: str, path: str) -> dict[str, Any]:
        with self._open(hive, path) as key:
            out, i = {}, 0
            while True:
                try:
                    name, data, _typ = self._w.EnumValue(key, i)
                except OSError:
                    return out
                out[name] = data
                i += 1


def _win_set_binary(self, hive: str, path: str, name: str, data: bytes) -> None:
    validate_registry_path(hive, path)
    with self._w.CreateKeyEx(self._hives[hive], path, 0, self._w.KEY_SET_VALUE) as key:
        self._w.SetValueEx(key, name, 0, self._w.REG_BINARY, bytes(data))


def _win_delete_value(self, hive: str, path: str, name: str) -> None:
    validate_registry_path(hive, path)
    try:
        with self._w.OpenKey(self._hives[hive], path, 0, self._w.KEY_SET_VALUE) as key:
            self._w.DeleteValue(key, name)
    except FileNotFoundError:
        pass


def _win_set_string(self, hive: str, path: str, name: str, value: str) -> None:
    validate_registry_path(hive, path)
    with self._w.CreateKeyEx(self._hives[hive], path, 0, self._w.KEY_SET_VALUE) as key:
        self._w.SetValueEx(key, name, 0, self._w.REG_SZ, value)


WinRegistry.set_string = _win_set_string  # type: ignore[attr-defined]
WinRegistry.set_binary = _win_set_binary  # type: ignore[attr-defined]
WinRegistry.delete_value = _win_delete_value  # type: ignore[attr-defined]


class RegistryWriter(Protocol):
    def set_binary(self, hive: str, path: str, name: str, data: bytes) -> None: ...
    def delete_value(self, hive: str, path: str, name: str) -> None: ...


class InMemoryRegistry:
    """Test double: {(hive, lowercase path): {value: data}}."""

    def __init__(self, tree: dict[tuple[str, str], dict[str, Any]] | None = None):
        self.tree: dict[tuple[str, str], dict[str, Any]] = {}
        self._orig: dict[tuple[str, str], str] = {}
        for (h, p), v in (tree or {}).items():
            self.tree[(h, p.lower())] = dict(v)
            self._orig[(h, p.lower())] = p

    def set(self, hive: str, path: str, **values: Any) -> None:
        self.tree.setdefault((hive, path.lower()), {}).update(values)
        self._orig[(hive, path.lower())] = path

    def set_binary(self, hive: str, path: str, name: str, data: bytes) -> None:
        validate_registry_path(hive, path)
        self.set(hive, path, **{name: bytes(data)})

    def delete_value(self, hive: str, path: str, name: str) -> None:
        validate_registry_path(hive, path)
        self.tree.get((hive, path.lower()), {}).pop(name, None)

    def subkeys(self, hive: str, path: str) -> list[str]:
        validate_registry_path(hive, path)
        prefix = path.lower().rstrip("\\") + "\\"
        found, exists = {}, (hive, path.lower()) in self.tree
        for (h, p), _ in self.tree.items():
            if h == hive and p.startswith(prefix):
                exists = True
                original = self._orig.get((h, p), p)
                found[original[len(prefix):].split("\\")[0]] = None
        if not exists:
            raise RegistryKeyNotFound(f"{hive}\\{path}")
        # return original-cased names where available
        return sorted(found)

    def values(self, hive: str, path: str) -> dict[str, Any]:
        validate_registry_path(hive, path)
        key = (hive, path.lower())
        if key not in self.tree:
            raise RegistryKeyNotFound(f"{hive}\\{path}")
        return dict(self.tree[key])


def read_values_safe(reader: RegistryReader, hive: str, path: str) -> dict[str, Any] | None:
    try:
        return reader.values(hive, path)
    except RegistryKeyNotFound:
        return None
