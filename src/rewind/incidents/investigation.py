"""Guided investigation: before/after comparison + correlated changes + observed behaviour."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from rewind.core.clock import fmt_local, utcnow
from rewind.core.constants import CORRELATION_DISCLAIMER
from rewind.correlation.engine import (
    METRIC_LABELS, METRIC_UNITS, METRICS_FOR, Finding, ProblemSpec, score_changes,
)
from rewind.database.repository import Repository
from rewind.diff.engine import compute_changes, count_by_type
from rewind.domain.models import Change
from rewind.significance.engine import assess_all


@dataclass
class BeforeAfter:
    before_ts: datetime
    after_ts: datetime
    counts_before: dict[str, int]
    counts_after: dict[str, int]
    changes: list[Change]


@dataclass
class InvestigationResult:
    spec: ProblemSpec
    created_at: datetime
    findings: list[Finding]
    observations: list[str]
    before_after: BeforeAfter
    disclaimer: str = CORRELATION_DISCLAIMER
    id: int | None = None
    coverage_note: str = ""

    @property
    def headline(self) -> str:
        strong = [f for f in self.findings if f.score >= 45]
        if not self.findings:
            return "No recorded changes were found around the selected time."
        if not strong:
            return "Changes were found near the selected time, but none lines up strongly with the problem."
        top = strong[0]
        return (f"{len(strong)} change(s) line up with the selected time. The strongest temporal correlation is with "
                f"“{top.change.display_name}” ({top.classification.lower()}, {top.score}/100). This does not prove causation.")


def compare_times(repo: Repository, before: datetime, after: datetime) -> BeforeAfter:
    first = repo.first_snapshot_started()
    if first and before < first:
        before = first
    b, a = repo.state_at(before), repo.state_at(after)
    changes = assess_all(compute_changes(b, a, when=after))
    return BeforeAfter(before, after, count_by_type(b), count_by_type(a), changes)


def observe_behaviour(repo: Repository, spec: ProblemSpec, now: datetime, split: datetime | None = None) -> list[str]:
    """Compare behaviour before/after `split` (the earliest candidate change, else the selected time)."""
    span = timedelta(minutes=max(spec.lookback_minutes, 60))
    t = split or spec.time
    out: list[str] = []
    names = dict.fromkeys(METRICS_FOR.get(spec.kind, {}) or ["cpu_usage_pct", "mem_used_pct"])
    if spec.kind in ("slow_pc", "other"):
        names.update(dict.fromkeys(["cpu_usage_pct", "mem_used_pct"]))
    names["boot_duration_s"] = None
    for name in names:
        before = [v for _, v in repo.metric_series(name, t - span, t)]
        after = [v for ts, v in repo.metric_series(name, t, min(t + span, now)) if ts > t]
        if name == "boot_duration_s":  # boots are rare; widen the lookup
            before = [v for _, v in repo.metric_series(name, t - timedelta(days=14), t)][-3:]
            after = [v for ts, v in repo.metric_series(name, t, min(spec.time + span, now)) if ts > t]
        if before and after:
            b, a = sum(before) / len(before), sum(after) / len(after)
            if abs(a - b) >= 0.01 * max(b, 1):
                u = METRIC_UNITS.get(name, "")
                out.append(f"{METRIC_LABELS.get(name, name)} changed from {b:.1f}{u} to {a:.1f}{u} around the selected time.")
    for ev in repo.events_between(spec.time - span, min(spec.time + span, now), ("unexpected_shutdown", "display_driver_reset")):
        out.append(f"{fmt_local(ev.ts, '%H:%M')} — {ev.summary}")
    return out


def run_investigation(repo: Repository, spec: ProblemSpec, now: datetime | None = None, window_seconds: int = 300) -> InvestigationResult:
    now = now or utcnow()
    lookback = timedelta(minutes=spec.lookback_minutes)
    tol = timedelta(minutes=spec.tolerance_minutes)
    changes = repo.changes_between(spec.time - lookback, spec.time + tol)

    def boots_after(ts: datetime) -> bool:
        return bool(repo.events_between(ts, now, ("boot",)))

    def present(c: Change) -> bool:
        return repo.entity_present(c.entity_type, c.entity_key)

    proc_cache: dict[tuple, list] = {}

    def processes_after(start: datetime, end: datetime):
        key = (start, end)
        if key not in proc_cache:
            window_end = min(end, now)
            cpu_all = repo.metrics_with_prefix("proc_cpu_pct:", start, window_end)
            mem_all = repo.metrics_with_prefix("proc_mem_mb:", start, window_end)
            out = []
            for name, series in cpu_all.items():
                pname = name.split(":", 1)[1]
                cpu = [v for _, v in series]
                mem = [v for _, v in mem_all.get(f"proc_mem_mb:{pname}", [])]
                out.append((pname, sum(cpu) / len(cpu), (sum(mem) / len(mem)) if mem else 0.0))
            proc_cache[key] = out
        return proc_cache[key]

    findings = score_changes(changes, spec, lambda n, a, b: repo.metric_series(n, a, b), now,
                             boots_after, present, window_seconds, processes_after)
    after = min(now, spec.time + timedelta(minutes=spec.after_minutes))
    ba = compare_times(repo, spec.time - lookback, after)
    note = ""
    first = repo.first_snapshot_started()
    if first is None:
        note = "No snapshots exist yet, so there is no history to investigate."
    elif first > spec.time - lookback:
        note = (f"Rewind's history begins at {fmt_local(first)}; changes before then are unknown, "
                "so the comparison starts there.")
    split = min((f.change.occurred_at for f in findings if f.score >= 20), default=None)
    return InvestigationResult(spec, now, findings, observe_behaviour(repo, spec, now, split), ba, coverage_note=note)


def save_investigation(repo: Repository, result: InvestigationResult) -> int:
    findings = [{
        "change_id": f.change.id, "title": f.change.semantic_text, "occurred_at": f.change.occurred_at,
        "score": f.score, "classification": f.classification, "group_title": f.group_title,
        "reasons": [{"label": r.label, "points": r.points, "explanation": r.explanation} for r in f.reasons],
    } for f in result.findings]
    iid = repo.save_investigation(
        result.spec.kind, result.spec.time, result.spec.lookback_minutes, result.before_after.before_ts,
        result.before_after.after_ts, result.headline, result.created_at, findings,
    )
    result.id = iid
    return iid
