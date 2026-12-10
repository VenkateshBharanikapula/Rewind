"""Activity grouping: fold related changes that happen close together into one logical operation."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from rewind.core.constants import Severity
from rewind.domain.models import Change

_STOP = {
    "the", "for", "and", "inc", "llc", "ltd", "corp", "windows", "microsoft", "program", "files", "exe",
    "service", "services", "update", "updater", "helper", "setup", "app", "apps", "application", "software",
    "system", "x86", "x64", "com", "users", "appdata", "local", "roaming", "programdata", "run", "startup",
    "agent", "client", "manager", "launcher", "task", "tasks", "driver", "network", "common", "data",
}
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")


def tokens(change: Change) -> set[str]:
    """Distinctive name fragments from the entity name, publisher and executable path."""
    a = change.attrs or {}
    texts = [change.display_name, str(a.get("name", "")), str(a.get("publisher", ""))]
    for key in ("executable", "install_location", "command"):
        v = str(a.get(key, ""))
        if v:
            parts = re.split(r"[\\/]", v)
            texts.extend(p for p in parts[:-1] if p and not p.endswith(":"))  # folders, not the filename
            texts.append(parts[-1])
    out: set[str] = set()
    for text in texts:
        for w in _WORD.findall(text):
            w = w.lower()
            if len(w) >= 3 and not w.isdigit() and w not in _STOP:
                out.add(w)
    return out


def related(a: set[str], b: set[str]) -> bool:
    for x in a:
        for y in b:
            if x == y or (len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x))):
                return True
    return False


@dataclass
class ActivityGroup:
    title: str
    subject: str
    start: datetime
    end: datetime
    changes: list[Change] = field(default_factory=list)

    @property
    def severity(self) -> Severity:
        return max((c.severity for c in self.changes), default=Severity.INFO)

    @property
    def key(self) -> str:
        raw = "|".join(sorted(f"{c.entity_type}:{c.entity_key}:{c.id}" for c in self.changes))
        return hashlib.sha1(raw.encode()).hexdigest()[:10]

    def lines(self) -> list[str]:
        sym = {"added": "+", "removed": "-", "modified": "~"}
        return [f"{sym[c.change_type]} {c.semantic_text}" for c in self.changes]


def _title(changes: list[Change]) -> tuple[str, str]:
    def pick(etype, ctype):
        return next((c for c in changes if c.entity_type == etype and c.change_type == ctype), None)

    app_added = pick("application", "added")
    if app_added:
        return "Application installation", app_added.display_name
    app_removed = pick("application", "removed")
    if app_removed:
        return "Application removal", app_removed.display_name
    app_mod = pick("application", "modified")
    if app_mod:
        return "Application update", app_mod.display_name
    drv = next((c for c in changes if c.entity_type == "driver"), None)
    if drv:
        return "Driver update", drv.display_name
    net = next((c for c in changes if c.entity_type in ("network_config", "network_adapter")), None)
    if net:
        return "Network configuration change", net.display_name
    first = changes[0]
    return f"Related changes ({len(changes)})", first.display_name


def group_changes(changes: list[Change], window: timedelta = timedelta(minutes=5)) -> list[ActivityGroup | Change]:
    """Return a chronological list mixing ActivityGroups (>=2 related changes) and single Changes."""
    items = sorted((c for c in changes if c.occurred_at), key=lambda c: (c.occurred_at, c.id or 0))
    n = len(items)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    toks = [tokens(c) for c in items]
    for i in range(n):
        for j in range(i + 1, n):
            if items[j].occurred_at - items[i].occurred_at > window:
                break
            if related(toks[i], toks[j]):
                parent[find(j)] = find(i)
    clusters: dict[int, list[Change]] = {}
    for i, c in enumerate(items):
        clusters.setdefault(find(i), []).append(c)
    out: list[ActivityGroup | Change] = []
    for members in clusters.values():
        if len(members) == 1:
            out.append(members[0])
        else:
            title, subject = _title(members)
            out.append(ActivityGroup(title, subject, members[0].occurred_at, members[-1].occurred_at, members))

    def start(x):
        return x.start if isinstance(x, ActivityGroup) else x.occurred_at

    return sorted(out, key=start)
