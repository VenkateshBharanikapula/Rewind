"""Compare two system states: ADDED / REMOVED / MODIFIED (UNCHANGED is simply absent)."""
from __future__ import annotations

from datetime import datetime
from typing import Iterable

from rewind.diff.semantic import describe
from rewind.domain.models import Change, FieldChange, StateEntry

State = dict[tuple[str, str], StateEntry]

# Fields that are descriptive noise for change detection.
IGNORED_FIELDS: dict[str, set[str]] = {
    "application": {"install_location"},
}


def compute_changes(
    before: State,
    after: State,
    removals_for: Iterable[str] | None = None,
    when: datetime | None = None,
) -> list[Change]:
    """`removals_for` limits REMOVED to entity types known to be fully observed in `after`
    (a failed/partial collector means 'unknown', never 'removed'). None = all types."""
    removable = None if removals_for is None else set(removals_for)
    changes: list[Change] = []
    for key in sorted(set(before) | set(after)):
        etype, nk = key
        b, a = before.get(key), after.get(key)
        if b is None and a is not None:
            c = Change(etype, nk, a.display_name, "added", after=a.attrs, occurred_at=when)
        elif a is None and b is not None:
            if removable is not None and etype not in removable:
                continue
            c = Change(etype, nk, b.display_name, "removed", before=b.attrs, occurred_at=when)
        else:
            ignored = IGNORED_FIELDS.get(etype, set())
            fcs = [
                FieldChange(f, b.attrs.get(f), a.attrs.get(f))
                for f in sorted(set(b.attrs) | set(a.attrs))
                if f not in ignored and b.attrs.get(f) != a.attrs.get(f)
            ]
            if not fcs:
                continue
            c = Change(etype, nk, a.display_name, "modified", fcs, before=b.attrs, after=a.attrs, occurred_at=when)
        c.semantic_text = describe(c)
        changes.append(c)
    return changes


def count_by_type(state: State) -> dict[str, int]:
    out: dict[str, int] = {}
    for (etype, _k) in state:
        out[etype] = out.get(etype, 0) + 1
    return out


def summarize(changes: list[Change]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for c in changes:
        out.setdefault(c.entity_type, {"added": 0, "removed": 0, "modified": 0})[c.change_type] += 1
    return out
