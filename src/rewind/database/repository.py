"""All SQL lives here. Other layers talk to the database only through Repository."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

from rewind.core.clock import iso, parse_iso
from rewind.core.constants import ANALYSIS_VERSION, SCHEMA_VERSION, Severity
from rewind.domain.models import (
    Change,
    CollectionResult,
    EventRecord,
    FieldChange,
    Item,
    Metric,
    StateEntry,
    content_hash,
)

State = dict[tuple[str, str], StateEntry]


class Repository:
    def __init__(self, conn: sqlite3.Connection, db_file: "Path | None" = None):
        self.conn = conn
        self.db_file = db_file

    # ------------------------------------------------------------------ meta
    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES (?,?)", (key, value))

    # ------------------------------------------------------------- snapshots
    def create_snapshot(self, kind: str, started_at: datetime, system_id: str, trigger: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO snapshots(kind,trigger,started_at,status,schema_version,analysis_version,system_id)"
            " VALUES (?,?,?,?,?,?,?)",
            (kind, trigger, iso(started_at), "running", SCHEMA_VERSION, ANALYSIS_VERSION, system_id),
        )
        return int(cur.lastrowid)

    def finish_snapshot(self, sid: int, finished_at: datetime, duration_ms: int, status: str, summary: dict) -> None:
        self.conn.execute(
            "UPDATE snapshots SET finished_at=?, duration_ms=?, status=?, summary=? WHERE id=?",
            (iso(finished_at), duration_ms, status, json.dumps(summary), sid),
        )

    def add_collector_result(self, sid: int, r: CollectionResult) -> None:
        self.conn.execute(
            "INSERT INTO collector_results(snapshot_id,collector,version,status,duration_ms,item_count,source,warnings,errors)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                sid, r.collector, r.version, r.status, r.duration_ms, len(r.items), r.source,
                json.dumps(r.warnings), json.dumps([{"code": e.code, "message": e.message} for e in r.errors]),
            ),
        )

    def has_prior_ok(self, collector: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM collector_results WHERE collector=? AND status='ok' LIMIT 1", (collector,)
        ).fetchone()
        return row is not None

    def list_snapshots(self, limit: int = 50, since: datetime | None = None) -> list[dict]:
        sql = "SELECT * FROM snapshots"
        args: list = []
        if since:
            sql += " WHERE started_at >= ?"
            args.append(iso(since))
        sql += " ORDER BY started_at DESC, id DESC LIMIT ?"
        args.append(limit)
        return [self._snap(r) for r in self.conn.execute(sql, args)]

    def get_snapshot(self, sid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM snapshots WHERE id=?", (sid,)).fetchone()
        return self._snap(r) if r else None

    def latest_snapshot(self, kinds: Iterable[str] | None = None, statuses: Iterable[str] | None = None) -> dict | None:
        sql, args = "SELECT * FROM snapshots WHERE 1=1", []
        if kinds:
            kinds = list(kinds)
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            args += kinds
        if statuses:
            statuses = list(statuses)
            sql += f" AND status IN ({','.join('?' * len(statuses))})"
            args += statuses
        sql += " ORDER BY started_at DESC, id DESC LIMIT 1"
        r = self.conn.execute(sql, args).fetchone()
        return self._snap(r) if r else None

    def first_snapshot_started(self) -> datetime | None:
        r = self.conn.execute("SELECT MIN(started_at) FROM snapshots").fetchone()
        return parse_iso(r[0]) if r and r[0] else None

    def entity_present(self, etype: str, key: str) -> bool:
        r = self.conn.execute(
            "SELECT removed_at FROM entities WHERE entity_type=? AND natural_key=?", (etype, key)
        ).fetchone()
        return bool(r) and r[0] is None

    def snapshot_before(self, ts: datetime) -> dict | None:
        r = self.conn.execute(
            "SELECT * FROM snapshots WHERE started_at < ? AND status!='running' ORDER BY started_at DESC LIMIT 1",
            (iso(ts),),
        ).fetchone()
        return self._snap(r) if r else None

    def collector_results(self, sid: int) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM collector_results WHERE snapshot_id=? ORDER BY id", (sid,))
        out = []
        for r in rows:
            d = dict(r)
            d["warnings"] = json.loads(d["warnings"] or "[]")
            d["errors"] = json.loads(d["errors"] or "[]")
            out.append(d)
        return out

    def ok_entity_types(self, sid: int, collector_types: dict[str, tuple[str, ...]]) -> set[str]:
        """Entity types that were fully collected (status ok) in a snapshot."""
        types: set[str] = set()
        for r in self.collector_results(sid):
            if r["status"] == "ok":
                types.update(collector_types.get(r["collector"], ()))
        return types

    @staticmethod
    def _snap(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["summary"] = json.loads(d["summary"]) if d.get("summary") else {}
        return d

    # -------------------------------------------------------------- entities
    def current_state(self, types: Iterable[str]) -> State:
        types = list(types)
        if not types:
            return {}
        q = (
            "SELECT e.entity_type, e.natural_key, e.display_name, v.payload FROM entities e "
            "JOIN entity_versions v ON v.entity_id=e.id AND v.valid_to IS NULL "
            f"WHERE e.removed_at IS NULL AND e.entity_type IN ({','.join('?' * len(types))})"
        )
        return {
            (r[0], r[1]): StateEntry(r[2], json.loads(r[3])) for r in self.conn.execute(q, types)
        }

    def state_at(self, ts: datetime, types: Iterable[str] | None = None) -> State:
        t = iso(ts)
        sql = (
            "SELECT e.entity_type, e.natural_key, e.display_name, v.payload FROM entity_versions v "
            "JOIN entities e ON e.id=v.entity_id WHERE v.valid_from <= ? AND (v.valid_to IS NULL OR v.valid_to > ?)"
        )
        args: list = [t, t]
        if types is not None:
            types = list(types)
            if not types:
                return {}
            sql += f" AND e.entity_type IN ({','.join('?' * len(types))})"
            args += types
        return {(r[0], r[1]): StateEntry(r[2], json.loads(r[3])) for r in self.conn.execute(sql, args)}

    def apply_items(
        self, sid: int, ts: datetime, entity_types: Iterable[str], items: list[Item], allow_removals: bool
    ) -> dict[tuple[str, str], int]:
        """Persist observations. Returns {(type,key): entity_id}. Unchanged entities reuse their version."""
        t = iso(ts)
        entity_types = list(entity_types)
        ids: dict[tuple[str, str], int] = {}
        seen: set[tuple[str, str]] = set()
        for it in items:
            key = (it.entity_type, it.natural_key)
            seen.add(key)
            h = content_hash(it.attrs)
            row = self.conn.execute(
                "SELECT e.id, e.removed_at, v.id, v.content_hash FROM entities e "
                "LEFT JOIN entity_versions v ON v.entity_id=e.id AND v.valid_to IS NULL "
                "WHERE e.entity_type=? AND e.natural_key=?",
                key,
            ).fetchone()
            payload = json.dumps(it.attrs, sort_keys=True, default=str)
            if row is None:
                eid = self.conn.execute(
                    "INSERT INTO entities(entity_type,natural_key,display_name,first_seen,last_seen) VALUES (?,?,?,?,?)",
                    (it.entity_type, it.natural_key, it.display_name, t, t),
                ).lastrowid
                vid = self._new_version(eid, h, payload, t, sid)
            else:
                eid, removed_at, vid, vhash = row
                if removed_at is not None:
                    self.conn.execute("UPDATE entities SET removed_at=NULL WHERE id=?", (eid,))
                    vid = self._new_version(eid, h, payload, t, sid)
                elif vhash != h:
                    self.conn.execute("UPDATE entity_versions SET valid_to=? WHERE id=?", (t, vid))
                    vid = self._new_version(eid, h, payload, t, sid)
                if row[0] is not None and it.display_name:
                    self.conn.execute("UPDATE entities SET display_name=? WHERE id=?", (it.display_name, eid))
            ids[key] = eid
            self.conn.execute(
                "INSERT OR IGNORE INTO snapshot_members(snapshot_id, version_id) VALUES (?,?)", (sid, vid)
            )
        if entity_types:
            marks = ",".join("?" * len(entity_types))
            self.conn.execute(
                f"UPDATE entities SET last_seen=? WHERE removed_at IS NULL AND entity_type IN ({marks})",
                [t, *entity_types],
            )
        if allow_removals and entity_types:
            marks = ",".join("?" * len(entity_types))
            rows = self.conn.execute(
                f"SELECT id, entity_type, natural_key FROM entities WHERE removed_at IS NULL AND entity_type IN ({marks})",
                entity_types,
            ).fetchall()
            for eid, et, nk in rows:
                if (et, nk) not in seen:
                    self.conn.execute("UPDATE entities SET removed_at=? WHERE id=?", (t, eid))
                    self.conn.execute(
                        "UPDATE entity_versions SET valid_to=? WHERE entity_id=? AND valid_to IS NULL", (t, eid)
                    )
                    ids[(et, nk)] = eid
        return ids

    def _new_version(self, eid: int, h: str, payload: str, t: str, sid: int) -> int:
        return int(
            self.conn.execute(
                "INSERT INTO entity_versions(entity_id,content_hash,payload,valid_from,first_snapshot_id) VALUES (?,?,?,?,?)",
                (eid, h, payload, t, sid),
            ).lastrowid
        )

    def entity_id(self, etype: str, key: str) -> int | None:
        r = self.conn.execute(
            "SELECT id FROM entities WHERE entity_type=? AND natural_key=?", (etype, key)
        ).fetchone()
        return r[0] if r else None

    def list_entities(self, etype: str, include_removed: bool = False) -> list[dict]:
        sql = (
            "SELECT e.id, e.natural_key, e.display_name, e.first_seen, e.last_seen, e.removed_at, v.payload "
            "FROM entities e LEFT JOIN entity_versions v ON v.entity_id=e.id AND v.valid_to IS NULL "
            "WHERE e.entity_type=?"
        )
        if not include_removed:
            sql += " AND e.removed_at IS NULL"
        sql += " ORDER BY e.display_name COLLATE NOCASE"
        out = []
        for r in self.conn.execute(sql, (etype,)):
            attrs = json.loads(r[6]) if r[6] else {}
            if r[6] is None:  # removed entity: show its last version
                last = self.conn.execute(
                    "SELECT payload FROM entity_versions WHERE entity_id=? ORDER BY valid_from DESC LIMIT 1", (r[0],)
                ).fetchone()
                attrs = json.loads(last[0]) if last else {}
            out.append(
                {"id": r[0], "key": r[1], "name": r[2], "first_seen": r[3], "last_seen": r[4],
                 "removed_at": r[5], "attrs": attrs}
            )
        return out

    def entity_versions(self, etype: str, key: str) -> list[dict]:
        eid = self.entity_id(etype, key)
        if eid is None:
            return []
        rows = self.conn.execute(
            "SELECT valid_from, valid_to, payload FROM entity_versions WHERE entity_id=? ORDER BY valid_from", (eid,)
        )
        return [{"valid_from": r[0], "valid_to": r[1], "attrs": json.loads(r[2])} for r in rows]

    def count_by_type(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT entity_type, COUNT(*) FROM entities WHERE removed_at IS NULL GROUP BY entity_type"
        )
        return {r[0]: r[1] for r in rows}

    # --------------------------------------------------------------- changes
    def insert_changes(self, sid: int, prev_sid: int | None, changes: list[Change], detected_at: datetime,
                       ids: dict[tuple[str, str], int] | None = None) -> None:
        for c in changes:
            c.snapshot_id = sid
            c.detected_at = detected_at
            details = {
                "field_changes": [{"field": f.field, "old": f.old, "new": f.new} for f in c.field_changes],
                "factors": c.factors,
                "after": c.after,
                "before": c.before if c.change_type == "removed" else None,
            }
            eid = (ids or {}).get((c.entity_type, c.entity_key)) or self.entity_id(c.entity_type, c.entity_key)
            cur = self.conn.execute(
                "INSERT INTO changes(snapshot_id,prev_snapshot_id,entity_id,entity_type,entity_key,display_name,change_type,"
                "occurred_at,detected_at,semantic_text,severity,score,why,details,analysis_version) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    sid, prev_sid, eid, c.entity_type, c.entity_key, c.display_name, c.change_type,
                    iso(c.occurred_at or detected_at), iso(detected_at), c.semantic_text, int(c.severity),
                    c.score, c.why, json.dumps(details, default=str), ANALYSIS_VERSION,
                ),
            )
            c.id = int(cur.lastrowid)

    @staticmethod
    def _change(r: sqlite3.Row) -> Change:
        d = json.loads(r["details"]) if r["details"] else {}
        return Change(
            entity_type=r["entity_type"], entity_key=r["entity_key"], display_name=r["display_name"],
            change_type=r["change_type"],
            field_changes=[FieldChange(f["field"], f["old"], f["new"]) for f in d.get("field_changes", [])],
            after=d.get("after"), before=d.get("before"),
            occurred_at=parse_iso(r["occurred_at"]), detected_at=parse_iso(r["detected_at"]),
            semantic_text=r["semantic_text"], severity=Severity(r["severity"]), score=r["score"], why=r["why"],
            factors=[tuple(f) for f in d.get("factors", [])], id=r["id"], snapshot_id=r["snapshot_id"],
        )

    def get_change(self, cid: int) -> Change | None:
        r = self.conn.execute("SELECT * FROM changes WHERE id=?", (cid,)).fetchone()
        return self._change(r) if r else None

    def changes_between(self, start: datetime, end: datetime, min_severity: int = 0,
                        entity_type: str | None = None, text: str | None = None) -> list[Change]:
        sql = "SELECT * FROM changes WHERE occurred_at >= ? AND occurred_at <= ? AND severity >= ?"
        args: list = [iso(start), iso(end), int(min_severity)]
        if entity_type:
            sql += " AND entity_type=?"
            args.append(entity_type)
        if text:
            sql += " AND (semantic_text LIKE ? OR display_name LIKE ?)"
            args += [f"%{text}%", f"%{text}%"]
        sql += " ORDER BY occurred_at, id"
        return [self._change(r) for r in self.conn.execute(sql, args)]

    def changes_for_entity(self, etype: str, key: str) -> list[Change]:
        rows = self.conn.execute(
            "SELECT * FROM changes WHERE entity_type=? AND entity_key=? ORDER BY occurred_at", (etype, key)
        )
        return [self._change(r) for r in rows]

    def changes_after_id(self, last_id: int, min_severity: int) -> list[Change]:
        rows = self.conn.execute(
            "SELECT * FROM changes WHERE id > ? AND severity >= ? ORDER BY id", (last_id, int(min_severity))
        )
        return [self._change(r) for r in rows]

    # ---------------------------------------------------------------- events
    def insert_events(self, events: Iterable[EventRecord]) -> int:
        n = 0
        for e in events:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO events(ts,source,event_id,category,subject,summary,raw_ref) VALUES (?,?,?,?,?,?,?)",
                (iso(e.ts), e.source, e.event_id, e.category, e.subject, e.summary, e.raw_ref),
            )
            n += cur.rowcount
        return n

    def events_between(self, start: datetime, end: datetime, categories: Iterable[str] | None = None) -> list[EventRecord]:
        sql = "SELECT * FROM events WHERE ts >= ? AND ts <= ?"
        args: list = [iso(start), iso(end)]
        if categories:
            categories = list(categories)
            sql += f" AND category IN ({','.join('?' * len(categories))})"
            args += categories
        sql += " ORDER BY ts, id"
        return [
            EventRecord(parse_iso(r["ts"]), r["source"], r["event_id"], r["category"], r["summary"], r["subject"], r["raw_ref"] or "")
            for r in self.conn.execute(sql, args)
        ]

    # --------------------------------------------------------------- metrics
    def insert_metrics(self, ts: datetime, metrics: Iterable[Metric]) -> None:
        self.conn.executemany(
            "INSERT INTO system_metrics(ts,name,value) VALUES (?,?,?)",
            [(iso(m.ts or ts), m.name, float(m.value)) for m in metrics],
        )

    def metric_series(self, name: str, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
        rows = self.conn.execute(
            "SELECT ts, value FROM system_metrics WHERE name=? AND ts>=? AND ts<=? ORDER BY ts",
            (name, iso(start), iso(end)),
        )
        out = [(parse_iso(r[0]), r[1]) for r in rows]
        # hourly roll-ups cover data older than the detailed-retention window
        hours = self.conn.execute(
            "SELECT hour, value FROM system_metrics_hourly WHERE name=? AND hour>=? AND hour<=? ORDER BY hour",
            (name, iso(start)[:13] + ":00:00.000000Z", iso(end)),
        )
        raw_hours = {iso(t)[:13] for t, _ in out}
        for r in hours:
            if r[0][:13] not in raw_hours:
                out.append((parse_iso(r[0]), r[1]))
        return sorted(out)

    def metrics_with_prefix(self, prefix: str, start: datetime, end: datetime) -> dict[str, list[tuple[datetime, float]]]:
        """All series whose name starts with `prefix` inside [start, end] in ONE query (avoids N+1 per process name)."""
        out: dict[str, list[tuple[datetime, float]]] = {}
        rows = self.conn.execute(
            "SELECT name, ts, value FROM system_metrics WHERE name >= ? AND name < ? AND ts >= ? AND ts <= ? ORDER BY name, ts",
            (prefix, prefix + "\uffff", iso(start), iso(end)))
        for name, ts, value in rows:
            out.setdefault(name, []).append((parse_iso(ts), value))
        return out

    def metric_names(self, prefix: str = "") -> list[str]:
        rows = self.conn.execute("SELECT DISTINCT name FROM system_metrics WHERE name LIKE ?", (prefix + "%",))
        return sorted(r[0] for r in rows)

    # -------------------------------------------------------- investigations
    def save_investigation(self, problem: str, problem_time: datetime, lookback_min: int, before: datetime,
                           after: datetime, summary: str, created: datetime, findings: list[dict]) -> int:
        iid = int(self.conn.execute(
            "INSERT INTO investigations(created_at,problem,problem_time,lookback_min,before_ts,after_ts,summary,analysis_version)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (iso(created), problem, iso(problem_time), lookback_min, iso(before), iso(after), summary, ANALYSIS_VERSION),
        ).lastrowid)
        for f in findings:
            self.conn.execute(
                "INSERT INTO investigation_findings(investigation_id,change_id,title,occurred_at,score,classification,reasons,group_title)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, f["change_id"], f["title"], iso(f["occurred_at"]), f["score"], f["classification"],
                 json.dumps(f["reasons"]), f.get("group_title")),
            )
        return iid

    def list_investigations(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM investigations ORDER BY created_at DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def get_investigation(self, iid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM investigations WHERE id=?", (iid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["findings"] = [
            {**dict(f), "reasons": json.loads(f["reasons"])}
            for f in self.conn.execute(
                "SELECT * FROM investigation_findings WHERE investigation_id=? ORDER BY score DESC", (iid,)
            )
        ]
        return d

    def recent_changed_keys(self, etype: str, since: datetime, change_type: str | None = None) -> set[str]:
        sql, args = "SELECT DISTINCT entity_key FROM changes WHERE entity_type=? AND occurred_at>=?", [etype, iso(since)]
        if change_type:
            sql += " AND change_type=?"
            args.append(change_type)
        return {r[0] for r in self.conn.execute(sql, args)}

    def delete_investigation(self, iid: int) -> None:
        self.conn.execute("DELETE FROM investigations WHERE id=?", (iid,))

    def delete_report(self, rid: int) -> None:
        self.conn.execute("DELETE FROM reports WHERE id=?", (rid,))

    def scalar(self, sql: str, args: tuple = ()) -> int:
        r = self.conn.execute(sql, args).fetchone()
        return int(r[0]) if r and r[0] is not None else 0

    def add_report(self, created: datetime, investigation_id: int | None, fmt: str, path: str) -> int:
        return int(self.conn.execute(
            "INSERT INTO reports(created_at,investigation_id,format,path) VALUES (?,?,?,?)",
            (iso(created), investigation_id, fmt, path),
        ).lastrowid)

    def list_reports(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM reports ORDER BY created_at DESC")]

    # ------------------------------------------------------------- retention
    def apply_retention(self, now: datetime, detailed_days: int, aggregated_days: int, major_days: int) -> dict:
        t_detail = iso(now - timedelta(days=detailed_days))
        t_aggr = iso(now - timedelta(days=aggregated_days))
        t_major = iso(now - timedelta(days=major_days))
        out: dict[str, int] = {}
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            out["metrics_rolled_up"] = c.execute(
                "INSERT OR REPLACE INTO system_metrics_hourly(hour,name,value,n) "
                "SELECT substr(ts,1,13)||':00:00.000000Z', name, AVG(value), COUNT(*) FROM system_metrics "
                "WHERE ts < ? GROUP BY substr(ts,1,13), name",
                (t_detail,),
            ).rowcount
            out["metrics_deleted"] = c.execute("DELETE FROM system_metrics WHERE ts < ?", (t_detail,)).rowcount
            c.execute("DELETE FROM system_metrics_hourly WHERE hour < ?", (t_aggr,))
            out["snapshots_deleted"] = c.execute("DELETE FROM snapshots WHERE started_at < ?", (t_detail,)).rowcount
            out["versions_deleted"] = c.execute(
                "DELETE FROM entity_versions WHERE valid_to IS NOT NULL AND valid_to < ?", (t_aggr,)
            ).rowcount
            c.execute(
                "DELETE FROM entities WHERE removed_at IS NOT NULL AND removed_at < ? "
                "AND NOT EXISTS (SELECT 1 FROM entity_versions v WHERE v.entity_id = entities.id)",
                (t_aggr,),
            )
            out["changes_deleted"] = c.execute(
                "DELETE FROM changes WHERE (severity < 3 AND occurred_at < ?) OR occurred_at < ?", (t_aggr, t_major)
            ).rowcount
            out["events_deleted"] = c.execute("DELETE FROM events WHERE ts < ?", (t_aggr,)).rowcount
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("COMMIT")
        return out

    def db_info(self) -> dict:
        size = 0
        if self.db_file and Path(self.db_file).exists():
            size = Path(self.db_file).stat().st_size
            for suffix in ("-wal", "-shm"):
                p = Path(str(self.db_file) + suffix)
                if p.exists():
                    size += p.stat().st_size
        oldest = self.conn.execute("SELECT MIN(started_at) FROM snapshots").fetchone()[0]
        counts = {
            t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("snapshots", "entities", "entity_versions", "changes", "events", "system_metrics")
        }
        return {
            "path": str(self.db_file) if self.db_file else None,
            "size_bytes": size,
            "oldest_snapshot": oldest,
            "schema_version": self.get_meta("schema_version"),
            "counts": counts,
            "simulation": self.get_meta("simulation") == "1",
        }
