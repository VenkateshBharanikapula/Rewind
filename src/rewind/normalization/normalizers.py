"""Pure helpers that turn raw Windows strings into clean, comparable values."""
from __future__ import annotations

import re
from datetime import datetime

_EXE = re.compile(
    r'^\s*"(?P<q>[^"]+)"|^\s*(?P<u>.+?\.(?:exe|com|bat|cmd|sys|dll|msc|ps1|vbs|lnk))(?=\s|$)', re.I
)
_SECRET_NAME = re.compile(r"(key|token|secret|passw|credential|api)", re.I)
USER_WRITABLE_MARKERS = ("\\appdata\\", "\\temp\\", "\\users\\public\\", "\\downloads\\", "\\programdata\\")


def extract_executable(command: str | None) -> str:
    """'"C:\\A B\\x.exe" -arg' -> 'C:\\A B\\x.exe'. Returns '' if nothing sensible."""
    if not command:
        return ""
    command = command.strip()
    if command.startswith("\\??\\"):
        command = command[4:]
    m = _EXE.match(command)
    if m:
        return (m.group("q") or m.group("u")).strip()
    return command.split(" ")[0] if command else ""


def is_user_writable_path(path: str | None) -> bool:
    if not path:
        return False
    p = path.lower().replace("/", "\\")
    return any(marker in p for marker in USER_WRITABLE_MARKERS)


def parse_install_date(value) -> str | None:
    """Uninstall-key InstallDate (YYYYMMDD) -> 'YYYY-MM-DD'."""
    if value is None:
        return None
    s = str(value).strip()
    if re.fullmatch(r"\d{8}", s):
        try:
            return datetime.strptime(s, "%Y%m%d").strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def version_tuple(v: str | None) -> tuple:
    if not v:
        return ()
    parts = re.findall(r"\d+", str(v))
    return tuple(int(p) for p in parts[:6])


def normalize_start_type(raw) -> str:
    mapping = {"auto": "automatic", "automatic": "automatic", "manual": "manual", "demand": "manual",
               "disabled": "disabled", "boot": "boot", "system": "system", 2: "automatic", 3: "manual",
               4: "disabled", 0: "boot", 1: "system"}
    key = raw.lower() if isinstance(raw, str) else raw
    return mapping.get(key, str(raw).lower())


def is_secret_name(name: str) -> bool:
    return bool(_SECRET_NAME.search(name))


def clean_str(value) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def looks_like_vpn(name: str) -> bool:
    n = name.lower()
    return any(w in n for w in ("vpn", "tap-windows", "wireguard", "openvpn", "tunnel", "anyconnect", "nordlynx", "zerotier"))


def split_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [p for p in re.split(r"[,\s;]+", str(value)) if p]
