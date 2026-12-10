"""Optional, explicit, reversible startup actions (the same switch Task Manager's Startup tab uses).

Rewind never changes anything by itself. A plan shows exactly what would change; applying it records the previous
value so it can be undone; a snapshot afterwards puts the change on the timeline.
Nothing is deleted: disabling only flips the StartupApproved flag.
"""
from __future__ import annotations

import logging
import struct
from dataclasses import dataclass, field
from datetime import datetime

from rewind.collectors.windows.startup import APPROVED, APPROVED32, APPROVED_FOLDER, approved_state
from rewind.core.clock import iso, utcnow
from rewind.core.errors import NotFoundError, RewindError
from rewind.database.repository import Repository
from rewind.windows.registry import RegistryReader, RegistryWriter, read_values_safe

log = logging.getLogger("rewind.actions")
_FILETIME_EPOCH = 116444736000000000


class ActionError(RewindError):
    pass


def _filetime(now: datetime | None = None) -> bytes:
    ts = (now or utcnow()).timestamp()
    return struct.pack("<Q", int(ts * 10_000_000) + _FILETIME_EPOCH)


def approved_blob(enable: bool, now: datetime | None = None) -> bytes:
    """12-byte StartupApproved value: 02 00 00 00 = enabled; 03 00 00 00 + FILETIME = disabled."""
    return bytes([2, 0, 0, 0]) + b"\x00" * 8 if enable else bytes([3, 0, 0, 0]) + _filetime(now)


def target_for(location: str, name: str, filename: str | None) -> tuple[str, str, str] | None:
    """Map a startup entry to (hive, StartupApproved key, value name); None if it cannot be toggled."""
    table = {
        "HKCU Run": ("HKCU", APPROVED, name),
        "HKLM Run": ("HKLM", APPROVED, name),
        "HKLM Run (x86)": ("HKLM", APPROVED32, name),
        "User Startup folder": ("HKCU", APPROVED_FOLDER, filename or name),
        "All Users Startup folder": ("HKLM", APPROVED_FOLDER, filename or name),
    }
    return table.get(location)


@dataclass
class ActionPlan:
    kind: str                      # disable_startup | enable_startup
    entity_key: str
    display_name: str
    hive: str
    reg_path: str
    value_name: str
    current_state: str             # enabled | disabled
    new_state: str
    previous_hex: str | None
    new_hex: str
    requires_admin: bool
    command: str = ""
    warnings: list[str] = field(default_factory=list)
    blocked_reason: str | None = None

    @property
    def summary(self) -> list[str]:
        return [
            f"Startup entry: {self.display_name}",
            f"Change: {self.current_state} → {self.new_state}",
            f"Registry value: {self.hive}\\{self.reg_path}  [{self.value_name}]",
            "Nothing is deleted. The program stays installed and can be re-enabled at any time (Undo).",
        ] + self.warnings


def plan_startup_change(repo: Repository, entity_key: str, enable: bool, reader: RegistryReader, is_admin: bool) -> ActionPlan:
    ents = {e["key"]: e for e in repo.list_entities("startup")}
    ent = ents.get(entity_key)
    if not ent:
        raise NotFoundError(f"startup entry {entity_key!r} not found")
    a = ent["attrs"]
    tgt = target_for(a.get("location", ""), a.get("name", ent["name"]), a.get("filename"))
    plan_kind = "enable_startup" if enable else "disable_startup"
    if tgt is None:
        return ActionPlan(plan_kind, entity_key, ent["name"], "", "", "", a.get("state", "enabled"), "", None, "", False,
                          blocked_reason=f"{a.get('location', 'This')} entries cannot be switched on/off this way "
                                         "(RunOnce entries run once and are then removed by Windows).")
    hive, path, value = tgt
    existing = (read_values_safe(reader, hive, path) or {}).get(value)
    current = approved_state(existing)
    plan = ActionPlan(plan_kind, entity_key, ent["name"], hive, path, value, current, "enabled" if enable else "disabled",
                      existing.hex() if isinstance(existing, (bytes, bytearray)) else None,
                      approved_blob(enable).hex(), requires_admin=(hive == "HKLM"), command=a.get("command", ""))
    if current == plan.new_state:
        plan.blocked_reason = f"It is already {current}."
    elif plan.requires_admin and not is_admin:
        plan.blocked_reason = ("This entry applies to all users, so Windows requires administrator rights to change it. "
                               "Rewind does not elevate itself; run Rewind as administrator to change this one.")
    return plan


def apply_plan(repo: Repository, writer: RegistryWriter, reader: RegistryReader, plan: ActionPlan,
               now: datetime | None = None) -> int:
    if plan.blocked_reason:
        raise ActionError(plan.blocked_reason)
    now = now or utcnow()
    status, detail = "applied", ""
    try:
        writer.set_binary(plan.hive, plan.reg_path, plan.value_name, bytes.fromhex(plan.new_hex))
        after = (read_values_safe(reader, plan.hive, plan.reg_path) or {}).get(plan.value_name)
        if approved_state(after) != plan.new_state:
            raise ActionError("The change was written but did not read back as expected.")
    except PermissionError as exc:
        status, detail = "failed", f"Access denied: {exc}"
    except ActionError as exc:
        status, detail = "failed", str(exc)
    except OSError as exc:
        status, detail = "failed", str(exc)
    aid = int(repo.conn.execute(
        "INSERT INTO actions(created_at,kind,entity_type,entity_key,display_name,hive,reg_path,value_name,previous,applied,status,detail)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (iso(now), plan.kind, "startup", plan.entity_key, plan.display_name, plan.hive, plan.reg_path, plan.value_name,
         plan.previous_hex, plan.new_hex, status, detail)).lastrowid)
    log.info("action %s %s -> %s", aid, plan.kind, status, extra={"ctx": {"entry": plan.display_name}})
    if status != "applied":
        raise ActionError(detail)
    return aid


def undo_action(repo: Repository, writer: RegistryWriter, reader: RegistryReader, action_id: int,
                now: datetime | None = None) -> None:
    row = repo.conn.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
    if not row:
        raise NotFoundError(f"action {action_id} not found")
    if row["status"] != "applied":
        raise ActionError(f"Action {action_id} is {row['status']} and cannot be undone.")
    try:
        if row["previous"] is None:
            writer.delete_value(row["hive"], row["reg_path"], row["value_name"])
        else:
            writer.set_binary(row["hive"], row["reg_path"], row["value_name"], bytes.fromhex(row["previous"]))
    except PermissionError as exc:
        raise ActionError(f"Access denied: {exc}") from exc
    repo.conn.execute("UPDATE actions SET status='undone', undone_at=? WHERE id=?", (iso(now or utcnow()), action_id))


def list_actions(repo: Repository, limit: int = 50) -> list[dict]:
    return [dict(r) for r in repo.conn.execute("SELECT * FROM actions ORDER BY id DESC LIMIT ?", (limit,))]
