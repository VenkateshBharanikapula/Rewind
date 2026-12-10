"""Global search across changes, entities, events and snapshot dates."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from rewind.core.clock import fmt_local, iso
from rewind.database.repository import Repository

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


@dataclass
class SearchHit:
    kind: str       # change | application | service | ... | event | snapshot
    title: str
    detail: str
    when: str = ""
    ref: str = ""


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def parse_date_query(q: str, year: int) -> tuple[datetime, datetime] | None:
    q = q.strip().lower()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", q)
    if m:
        d = datetime(int(m[1]), int(m[2]), int(m[3])).astimezone()
    else:
        m = re.fullmatch(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})", q) or re.fullmatch(r"(\d{1,2})\s+([a-z]{3})[a-z]*", q)
        if not m:
            return None
        a, b = m.groups()
        mon, day = (a, b) if a.isalpha() else (b, a)
        if mon[:3] not in _MONTHS:
            return None
        try:
            d = datetime(year, _MONTHS[mon[:3]], int(day)).astimezone()
        except ValueError:
            return None
    return d, d + timedelta(days=1)


def search(repo: Repository, query: str, limit: int = 100, year: int | None = None) -> list[SearchHit]:
    q = query.strip()
    if not q:
        return []
    like = _like(q)
    hits: list[SearchHit] = []
    c = repo.conn
    for r in c.execute(
        "SELECT id, occurred_at, semantic_text, severity FROM changes WHERE semantic_text LIKE ? ESCAPE '\\' "
        "OR display_name LIKE ? ESCAPE '\\' ORDER BY occurred_at DESC LIMIT ?", (like, like, limit)):
        hits.append(SearchHit("change", r["semantic_text"], f"severity {r['severity']}", fmt_local(r["occurred_at"]), f"change:{r['id']}"))
    for r in c.execute(
        "SELECT entity_type, natural_key, display_name, removed_at FROM entities WHERE display_name LIKE ? ESCAPE '\\' "
        "OR natural_key LIKE ? ESCAPE '\\' ORDER BY display_name LIMIT ?", (like, like, limit)):
        hits.append(SearchHit(r["entity_type"], r["display_name"], "removed" if r["removed_at"] else "present", "", f"{r['entity_type']}:{r['natural_key']}"))
    for r in c.execute(
        "SELECT ts, category, summary FROM events WHERE summary LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\' "
        "ORDER BY ts DESC LIMIT ?", (like, like, limit)):
        hits.append(SearchHit("event", r["summary"], r["category"], fmt_local(r["ts"]), ""))
    rng = parse_date_query(q, year or datetime.now().year)
    if rng:
        for r in c.execute("SELECT id, kind, started_at, status FROM snapshots WHERE started_at >= ? AND started_at < ? ORDER BY started_at",
                           (iso(rng[0]), iso(rng[1]))):
            hits.append(SearchHit("snapshot", f"Snapshot #{r['id']} ({r['kind']})", r["status"], fmt_local(r["started_at"]), f"snapshot:{r['id']}"))
    if q.lower() in ("installed", "install", "installation"):
        for r in c.execute("SELECT id, occurred_at, semantic_text FROM changes WHERE entity_type='application' AND change_type='added' ORDER BY occurred_at DESC LIMIT ?", (limit,)):
            hits.append(SearchHit("change", r["semantic_text"], "installation", fmt_local(r["occurred_at"]), f"change:{r['id']}"))
    seen, out = set(), []
    for h in hits:
        k = (h.kind, h.title, h.when)
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out[:limit]
