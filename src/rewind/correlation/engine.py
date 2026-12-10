"""Transparent correlation scoring between changes and a user-reported problem.

Maximum 100 points per change:
  temporal proximity   0-30   closer to the problem time (and before it) scores higher
  category relevance   0-20   e.g. startup/service changes matter more for slow boots
  magnitude            0-20   from the change's significance level
  persistence          0-10   still present, and survived a reboot
  resource shift       0-15   a relevant metric moved after the change
  related process      0-10   a process matching the change's name became busy afterwards
  same activity        0-5    belongs to the same activity group as a strongly scored change

The result is correlation strength, never proof of causation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Sequence

from rewind.core.clock import human_delta
from rewind.domain.models import Change
from rewind.timeline.grouping import ActivityGroup, group_changes

PROBLEM_KINDS = {
    "slow_pc": "My PC became slow",
    "slow_boot": "Startup/boot became slow",
    "network": "Network or internet problems",
    "crash": "Crashes or freezes",
    "storage": "Disk space disappeared",
    "other": "Something else feels different",
}

_ALL = ("os", "hardware", "application", "service", "startup", "driver", "scheduled_task",
        "network_adapter", "network_config", "environment", "security", "storage_volume")
RELEVANCE: dict[str, dict[str, float]] = {
    "slow_pc": {"startup": 1, "service": 1, "scheduled_task": .8, "application": .7, "driver": .8, "os": .5,
                "hardware": .5, "security": .3, "network_config": .3, "network_adapter": .2, "environment": .3, "storage_volume": .3},
    "slow_boot": {"startup": 1, "service": 1, "driver": .8, "scheduled_task": .6, "os": .6, "application": .5,
                  "hardware": .4, "security": .2, "network_config": .2, "network_adapter": .3, "environment": .2, "storage_volume": .2},
    "network": {"network_config": 1, "network_adapter": 1, "driver": .7, "security": .6, "application": .4,
                "service": .4, "os": .4, "startup": .2, "scheduled_task": .2, "environment": .2, "hardware": .3, "storage_volume": 0},
    "crash": {"driver": 1, "os": .8, "application": .7, "hardware": .7, "service": .6, "startup": .4,
              "scheduled_task": .3, "security": .3, "network_config": .1, "network_adapter": .1, "environment": .2, "storage_volume": .3},
    "storage": {"storage_volume": 1, "application": .8, "scheduled_task": .4, "service": .4, "startup": .2, "os": .4,
                "driver": .1, "hardware": .2, "security": 0, "network_config": 0, "network_adapter": 0, "environment": 0},
    "other": {t: .5 for t in _ALL},
}
# metrics that matter per problem kind, with the minimum rise that counts as a shift
METRICS_FOR = {
    "slow_pc": {"cpu_usage_pct": ("abs", 3.0), "mem_used_pct": ("abs", 5.0)},
    "slow_boot": {"boot_duration_s": ("rel", 0.20)},
    "storage": {},  # disk metrics are per-volume; handled by name prefix below
}
METRIC_LABELS = {"cpu_usage_pct": "Background CPU usage", "mem_used_pct": "Memory in use",
                 "boot_duration_s": "Boot duration"}
METRIC_UNITS = {"cpu_usage_pct": "%", "mem_used_pct": "%", "boot_duration_s": " s"}


@dataclass
class ProblemSpec:
    kind: str
    time: datetime
    lookback_minutes: int = 120
    tolerance_minutes: int = 15
    after_minutes: int = 60

    @property
    def label(self) -> str:
        return PROBLEM_KINDS.get(self.kind, self.kind)


@dataclass
class Reason:
    label: str
    points: int
    explanation: str


@dataclass
class Finding:
    change: Change
    score: int
    classification: str
    reasons: list[Reason]
    group_title: str | None = None


def tokens_of_name(name: str) -> set[str]:
    import re

    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name.rsplit(".", 1)[0])
    return {w.lower() for w in words if len(w) >= 3}


def classify(score: int) -> str:
    if score >= 70:
        return "Strongly correlated"
    if score >= 45:
        return "Moderately correlated"
    if score >= 20:
        return "Weakly correlated"
    return "Unlikely to be related"


SeriesFn = Callable[[str, datetime, datetime], Sequence[tuple[datetime, float]]]
# Returns [(process name, avg cpu %, avg mem MB)] observed after `at` (within the span)
ProcFn = Callable[[datetime, datetime], Sequence[tuple[str, float, float]]]


def detect_shift(series: SeriesFn, metric: str, rule: tuple[str, float], at: datetime, span: timedelta,
                 limit: datetime) -> tuple[float, float] | None:
    before = [v for t, v in series(metric, at - span, at)]
    after = [v for t, v in series(metric, at, min(at + span, limit)) if t > at]
    if not before or not after:
        return None
    b, a = sum(before) / len(before), sum(after) / len(after)
    mode, threshold = rule
    rose = (a - b >= threshold) if mode == "abs" else (b > 0 and (a - b) / b >= threshold and a - b >= 5)
    return (b, a) if rose else None


def temporal_points(occurred: datetime, problem: datetime, lookback: timedelta, tolerance: timedelta) -> tuple[int, str]:
    delta = problem - occurred  # positive: change happened before the problem
    if timedelta(0) <= delta <= lookback:
        pts = 30 * math.exp(-delta.total_seconds() / (lookback.total_seconds() / 3))
        return round(pts), f"Occurred {human_delta(delta)} before the selected time"
    if -tolerance <= delta < timedelta(0):
        frac = 1 - abs(delta.total_seconds()) / tolerance.total_seconds()
        return round(12 * frac), f"Occurred {human_delta(delta)} after the selected time (the start time may be approximate)"
    return 0, "Outside the investigated window"


def score_changes(
    changes: Sequence[Change], spec: ProblemSpec, series: SeriesFn, now: datetime,
    boots_after: Callable[[datetime], bool], still_present: Callable[[Change], bool], window_seconds: int = 300,
    processes_after: "ProcFn | None" = None,
) -> list[Finding]:
    lookback, tol = timedelta(minutes=spec.lookback_minutes), timedelta(minutes=spec.tolerance_minutes)
    relevance = RELEVANCE.get(spec.kind, RELEVANCE["other"])
    candidates = [c for c in changes if c.occurred_at and spec.time - lookback <= c.occurred_at <= spec.time + tol]
    findings: dict[int, Finding] = {}
    for idx, c in enumerate(candidates):
        reasons: list[Reason] = []
        t_pts, t_expl = temporal_points(c.occurred_at, spec.time, lookback, tol)
        reasons.append(Reason("Temporal proximity", t_pts, t_expl))
        rel = relevance.get(c.entity_type, 0.3)
        reasons.append(Reason("Category relevance", round(20 * rel),
                              f"{c.entity_type.replace('_', ' ')} changes are {'highly' if rel >= .8 else 'moderately' if rel >= .4 else 'rarely'} "
                              f"relevant to “{spec.label}”"))
        reasons.append(Reason("Magnitude", min(20, 5 * int(c.severity)), f"Rated {c.severity.name} significance: {c.why}"))
        if c.change_type != "removed":
            present = still_present(c)
            if present and boots_after(c.occurred_at):
                reasons.append(Reason("Persistence", 10, "Still present and survived a reboot"))
            elif present:
                reasons.append(Reason("Persistence", 5, "Still present now (no reboot recorded since)"))
        if rel >= 0.5:
            for metric, rule in METRICS_FOR.get(spec.kind, {}).items():
                shift = detect_shift(series, metric, rule, c.occurred_at, lookback, now)
                if shift:
                    u = METRIC_UNITS.get(metric, "")
                    reasons.append(Reason("Resource shift", 15,
                                          f"{METRIC_LABELS.get(metric, metric)} rose from {shift[0]:.1f}{u} to {shift[1]:.1f}{u} after this change"))
                    break
        if processes_after and c.change_type != "removed" and c.entity_type in ("application", "service", "startup", "scheduled_task"):
            from rewind.timeline.grouping import related, tokens

            want = tokens(c)
            for pname, cpu, mem in processes_after(c.occurred_at, c.occurred_at + lookback):
                if (cpu >= 2.0 or mem >= 150) and related(want, {w for w in tokens_of_name(pname)}):
                    reasons.append(Reason("Related process", 10, f"A matching process, {pname}, was using {cpu:.1f}% CPU / {mem:.0f} MB afterwards"))
                    break
        total = min(100, sum(r.points for r in reasons))
        findings[idx] = Finding(c, total, classify(total), reasons)

    # same-activity bonus
    groups = group_changes(candidates, timedelta(seconds=window_seconds))
    by_obj = {id(c): i for i, c in enumerate(candidates)}
    for g in groups:
        if not isinstance(g, ActivityGroup):
            continue
        members = [findings[by_obj[id(c)]] for c in g.changes]
        strongest = max(members, key=lambda f: f.score)
        for f in members:
            f.group_title = f"{g.title}: {g.subject}"
            if f is not strongest and strongest.score >= 50:
                f.reasons.append(Reason("Same activity", 5, f"Part of the same activity as “{strongest.change.display_name}”"))
                f.score = min(100, f.score + 5)
                f.classification = classify(f.score)
    return sorted(findings.values(), key=lambda f: (-f.score, f.change.occurred_at))
