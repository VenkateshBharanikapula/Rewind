"""Hardened PowerShell runner: fixed executable path, no shell, hard timeout, scripts are code constants."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

from rewind.core.errors import CollectorFailure

_PRELUDE = "$ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"


def powershell_exe() -> str:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def run_powershell(script: str, timeout: float = 60) -> str:
    if sys.platform != "win32":
        raise CollectorFailure("UNAVAILABLE", "PowerShell collectors require Windows")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [powershell_exe(), "-NoProfile", "-NonInteractive", "-Command", _PRELUDE + script],
            capture_output=True, timeout=timeout, shell=False, creationflags=flags,
        )
    except subprocess.TimeoutExpired as exc:
        raise CollectorFailure("TIMEOUT", f"PowerShell exceeded {timeout:g}s") from exc
    except OSError as exc:
        raise CollectorFailure("EXEC_FAILED", str(exc)) from exc
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()[:300]
        code = "ACCESS_DENIED" if "denied" in err.lower() else "POWERSHELL_ERROR"
        raise CollectorFailure(code, err or f"exit code {proc.returncode}")
    return proc.stdout.decode("utf-8", "replace")


def run_powershell_json(script: str, timeout: float = 60) -> list[dict[str, Any]]:
    """Run a script that ends in ConvertTo-Json; always returns a list of dicts."""
    out = run_powershell(script, timeout).strip()
    if not out:
        return []
    try:
        data = json.loads(out.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        raise CollectorFailure("PARSE_ERROR", f"Unexpected PowerShell output: {exc}") from exc
    return data if isinstance(data, list) else [data]
