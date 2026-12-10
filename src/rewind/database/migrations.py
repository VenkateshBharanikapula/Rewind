"""Versioned SQL migrations. Upgrades never delete history; a backup is taken first."""
from __future__ import annotations

import logging
import re
import shutil
import sqlite3
from importlib import resources
from pathlib import Path

from rewind.core.errors import SchemaTooNewError

log = logging.getLogger("rewind.db")
_NAME = re.compile(r"^(\d{3})_.+\.sql$")


def _available() -> list[tuple[int, str, str]]:
    out = []
    folder = resources.files("rewind.database") / "migrations"
    for entry in folder.iterdir():
        m = _NAME.match(entry.name)
        if m:
            out.append((int(m.group(1)), entry.name, entry.read_text(encoding="utf-8")))
    return sorted(out)


def latest_version() -> int:
    return max(v for v, _, _ in _available())


def current_version(conn: sqlite3.Connection) -> int:
    has_meta = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'"
    ).fetchone()
    if not has_meta:
        return 0
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    return int(row[0]) if row else 0


def migrate(conn: sqlite3.Connection, db_file: "Path | None" = None) -> int:
    """Bring the database to the latest schema; returns the resulting version."""
    cur = current_version(conn)
    migrations = _available()
    newest = migrations[-1][0]
    if cur > newest:
        raise SchemaTooNewError(
            f"Database schema v{cur} is newer than this Rewind (v{newest}). Upgrade Rewind."
        )
    pending = [m for m in migrations if m[0] > cur]
    if not pending:
        return cur
    if cur > 0 and db_file is not None and Path(db_file).exists():
        backup = Path(str(db_file) + f".bak-v{cur}")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        shutil.copy2(db_file, backup)
        log.info("database backup written: %s", backup)
    for version, name, sql in pending:
        log.info("applying migration %s", name)
        try:
            conn.executescript(sql)
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    return current_version(conn)
