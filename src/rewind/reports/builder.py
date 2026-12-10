"""System Change Report: a plain data structure that exporters render to HTML/JSON/CSV/PDF."""
from __future__ import annotations

from rewind.core.clock import fmt_local, iso
from rewind.core.constants import APP_NAME, APP_VERSION, ENTITY_LABELS
from rewind.incidents.investigation import InvestigationResult


def build_report(result: InvestigationResult, title: str | None = None) -> dict:
    spec = result.spec
    ba = result.before_after
    major = [f for f in result.findings if f.score >= 20][:15] or result.findings[:10]
    return {
        "title": title or f"System change report: {spec.label}",
        "generator": f"{APP_NAME} {APP_VERSION}",
        "generated_at": iso(result.created_at),
        "investigation": {
            "problem": spec.label,
            "problem_kind": spec.kind,
            "selected_time": iso(spec.time),
            "selected_time_local": fmt_local(spec.time, "%Y-%m-%d %H:%M"),
            "lookback_minutes": spec.lookback_minutes,
        },
        "headline": result.headline,
        "coverage_note": result.coverage_note,
        "comparison": {
            "before": fmt_local(ba.before_ts, "%Y-%m-%d %H:%M"),
            "after": fmt_local(ba.after_ts, "%Y-%m-%d %H:%M"),
            "counts": [
                {"category": ENTITY_LABELS.get(t, t), "before": ba.counts_before.get(t, 0), "after": ba.counts_after.get(t, 0)}
                for t in sorted(set(ba.counts_before) | set(ba.counts_after))
            ],
            "new": [c.semantic_text for c in ba.changes if c.change_type == "added"],
            "modified": [c.semantic_text for c in ba.changes if c.change_type == "modified"],
            "removed": [c.semantic_text for c in ba.changes if c.change_type == "removed"],
        },
        "major_changes": [{
            "time": fmt_local(f.change.occurred_at, "%Y-%m-%d %H:%M:%S"),
            "summary": f.change.semantic_text,
            "significance": f.change.severity.name,
            "score": f.score,
            "classification": f.classification,
            "group": f.group_title,
            "why": [f"{r.label} (+{r.points}): {r.explanation}" for r in f.reasons if r.points],
        } for f in major],
        "observed_behaviour": result.observations,
        "limitations": [
            result.disclaimer,
            "Rewind records state at intervals; a change is timed from Windows events when available, "
            "otherwise from when it was first observed.",
            "Changes that Rewind does not collect are not represented here.",
        ],
    }
