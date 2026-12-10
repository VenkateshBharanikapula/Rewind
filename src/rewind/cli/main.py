"""rewind command line interface."""
from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

from rewind.core import paths
from rewind.core.clock import fmt_local, utcnow
from rewind.core.constants import APP_NAME, APP_VERSION, ENTITY_LABELS, TAGLINE, Severity
from rewind.core.errors import RewindError
from rewind.core.logging_setup import setup_logging
from rewind.core.timeparse import parse_user_datetime
from rewind.correlation.engine import PROBLEM_KINDS
from rewind.services.facade import RewindService

BANNER = "*** SIMULATION MODE: this data is simulated and is not your real system history ***"


def _table(rows: list[list], headers: list[str]) -> str:
    rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    out = [line, "  ".join("-" * w for w in widths)]
    out += ["  ".join(c.ljust(w) for c, w in zip(r, widths)) for r in rows]
    return "\n".join(out)


def _sev(s: Severity) -> str:
    return f"{s.icon} {s.name}"


def _open(args) -> RewindService:
    svc = RewindService(args.db, simulation=args.sim)
    if svc.is_simulation:
        print(BANNER)
    return svc


def cmd_status(a, svc: RewindService) -> int:
    st = svc.status()
    print(f"{APP_NAME} {APP_VERSION}: {TAGLINE}")
    print(f"Monitoring:            {'running' if st['monitoring'] else 'not running'}")
    print(f"Last full snapshot:    {fmt_local(st['last_full_snapshot'])} ({st['last_full_status'] or 'none yet'})")
    print(f"Changes today:         {st['changes_today']}  (significant: {st['significant_today']})")
    print(f"New applications:      {st['new_applications_today']}")
    print(f"Configuration changes: {st['configuration_changes_today']}")
    for c in st["recent_important"]:
        print(f"  {fmt_local(c.occurred_at, '%H:%M')}  {_sev(c.severity):<12} {c.semantic_text}")
    return 0


def cmd_snapshot(a, svc: RewindService) -> int:
    action = a.action or "take"
    if action == "list":
        rows = [[s["id"], fmt_local(s["started_at"], "%Y-%m-%d %H:%M:%S"), s["kind"], s["status"], s["duration_ms"] or ""]
                for s in svc.snapshots(a.limit)]
        print(_table(rows, ["ID", "Started", "Kind", "Status", "ms"]))
        return 0
    if action == "show":
        d = svc.snapshot_detail(a.id)
        print(f"Snapshot #{d['id']} {d['kind']} {d['status']} at {fmt_local(d['started_at'], '%Y-%m-%d %H:%M:%S')}")
        print(_table([[c["collector"], c["status"], c["item_count"], c["duration_ms"],
                       "; ".join(e["code"] + ": " + e["message"] for e in c["errors"])] for c in d["collectors"]],
                     ["Collector", "Status", "Items", "ms", "Errors"]))
        return 0
    out = svc.take_snapshot(a.kind, "manual")
    print(f"Snapshot #{out.snapshot_id} ({out.kind}) {out.status.upper()} in {out.duration_ms} ms; {len(out.changes)} change(s)")
    for r in out.results:
        flag = "" if r.status == "ok" else f"  <-- {r.status.upper()}: " + "; ".join(f"{e.code} {e.message}" for e in r.errors)
        print(f"  {r.collector:<16} {r.status:<8} {len(r.items):>5} items{flag}")
    if out.baseline_collectors:
        print("Baseline recorded for:", ", ".join(out.baseline_collectors))
    for c in out.changes:
        print(f"  {_sev(c.severity):<12} {c.semantic_text}")
    return 0 if out.status != "failed" else 1


def cmd_changes(a, svc: RewindService) -> int:
    ch = svc.changes(a.since, Severity.from_name(a.min_severity))
    if not ch:
        print("No changes recorded in that period.")
        return 0
    for c in ch:
        print(f"{fmt_local(c.occurred_at, '%Y-%m-%d %H:%M')}  {_sev(c.severity):<12} {c.semantic_text}")
        if a.why:
            print(f"      why: {c.why}")
    return 0


def cmd_timeline(a, svc: RewindService) -> int:
    for e in svc.timeline(a.since, min_severity=Severity.from_name(a.min_severity), text=a.search):
        print(f"{fmt_local(e.ts, '%Y-%m-%d %H:%M')}  [{e.severity.name}] {e.title}")
        for line in e.detail.splitlines():
            print(f"        {line}")
    return 0


def cmd_compare(a, svc: RewindService) -> int:
    cmp = svc.compare_snapshots(a.a, a.b)
    r = cmp.result
    print(f"Comparing #{cmp.a['id']} ({fmt_local(cmp.a['started_at'])})  ->  #{cmp.b['id']} ({fmt_local(cmp.b['started_at'])})")
    rows = [[ENTITY_LABELS.get(t, t), r.counts_before.get(t, 0), r.counts_after.get(t, 0)]
            for t in sorted(set(r.counts_before) | set(r.counts_after))]
    print(_table(rows, ["", "BEFORE", "AFTER"]))
    for title, kind, sym in (("NEW", "added", "+"), ("MODIFIED", "modified", "~"), ("REMOVED", "removed", "-")):
        items = [c for c in r.changes if c.change_type == kind]
        if items:
            print(f"\n{title}")
            for c in items:
                print(f"  {sym} {c.semantic_text}  [{c.severity.name}]")
    return 0


def cmd_investigate(a, svc: RewindService) -> int:
    when = parse_user_datetime(a.time) if a.time else utcnow()
    res = svc.investigate(a.problem, when, a.lookback)
    print(f"Investigation: {res.spec.label} around {fmt_local(when)} (looking back {a.lookback} min)")
    if res.coverage_note:
        print("Note:", res.coverage_note)
    print(res.headline, "\n")
    for i, f in enumerate(res.findings[: a.top], 1):
        print(f"{i}. {f.change.semantic_text}\n   {fmt_local(f.change.occurred_at, '%H:%M:%S')}  score {f.score}/100  {f.classification}"
              + (f"  [{f.group_title}]" if f.group_title else ""))
        if a.explain:
            for r in f.reasons:
                if r.points:
                    print(f"      +{r.points:<3} {r.label}: {r.explanation}")
    if res.observations:
        print("\nObserved behaviour:")
        for o in res.observations:
            print("  -", o)
    print("\n" + res.disclaimer)
    if a.report:
        path = svc.export_report(res, a.report, Path(a.output) if a.output else None)
        print("Report written:", path)
    return 0


def _entity_cmd(etype: str, cols):
    def run(a, svc: RewindService) -> int:
        if getattr(a, "history", None):
            ents = [e for e in svc.entities(etype, True) if a.history.lower() in e["name"].lower()]
            for e in ents:
                print(f"{e['name']}  (first seen {fmt_local(e['first_seen'])}{', removed ' + fmt_local(e['removed_at']) if e['removed_at'] else ''})")
                h = svc.entity_history(etype, e["key"])
                for v in h["versions"]:
                    print(f"   {fmt_local(v['valid_from'])}  {', '.join(f'{k}={v['attrs'].get(k)}' for k in cols[:3] if k in v['attrs'])}")
                for c in h["changes"]:
                    print(f"   - {fmt_local(c.occurred_at)}  {c.semantic_text}")
            return 0 if ents else 1
        rows = [[e["name"]] + [e["attrs"].get(c, "") if not isinstance(e["attrs"].get(c), list) else ",".join(e["attrs"][c]) for c in cols]
                + [fmt_local(e["first_seen"], "%Y-%m-%d")] for e in svc.entities(etype, getattr(a, "removed", False))]
        print(_table(rows, ["Name"] + [c.replace("_", " ").title() for c in cols] + ["First seen"]))
        return 0
    return run


def cmd_startup(a, svc: RewindService) -> int:
    name = a.disable or a.enable
    if not name:
        return _entity_cmd("startup", ["location", "state"])(a, svc)
    enable = bool(a.enable)
    matches = [e for e in svc.entities("startup") if name.lower() in e["name"].lower()]
    exact = [e for e in matches if e["name"].lower() == name.lower()]
    matches = exact or matches
    if len(matches) != 1:
        print(f"{len(matches)} startup entries match {name!r}: " + ", ".join(e["name"] for e in matches) if matches
              else f"No startup entry matches {name!r}.", file=sys.stderr)
        return 2
    plan = svc.plan_startup(matches[0]["key"], enable)
    print("\n".join(plan.summary))
    if plan.blocked_reason:
        print("\nNot possible: " + plan.blocked_reason, file=sys.stderr)
        return 2
    if not a.yes:
        if input("\nApply this change? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled. Nothing was changed.")
            return 0
    aid = svc.apply_startup(plan)
    print(f"Done (action #{aid}). Undo with:  rewind actions undo {aid}")
    return 0


def cmd_actions(a, svc: RewindService) -> int:
    if a.action == "undo":
        svc.undo_action(a.id)
        print(f"Action #{a.id} undone.")
        return 0
    rows = [[r["id"], fmt_local(r["created_at"], "%Y-%m-%d %H:%M"), r["kind"], r["display_name"], r["status"], r["detail"] or ""]
            for r in svc.actions()]
    print(_table(rows, ["ID", "When", "Action", "Entry", "Status", "Detail"]) if rows else "No actions have been performed.")
    return 0


def cmd_boot(a, svc: RewindService) -> int:
    an = svc.boot_analysis(a.days)
    for p in an.points[-15:]:
        print(f"{fmt_local(p.when, '%Y-%m-%d %H:%M')}  {p.seconds:6.0f} s  " + "█" * int(p.seconds / 3))
    print("\n" + an.message)
    for c in an.related_changes[:10]:
        print(f"  - {fmt_local(c.occurred_at, '%m-%d %H:%M')}  {c.semantic_text}")
    return 0


def cmd_health(a, svc: RewindService) -> int:
    for s in svc.health_series(a.range):
        if not s.points:
            print(f"{s.label:<24} no data")
            continue
        d = s.delta
        print(f"{s.label:<24} {s.first:8.1f}{s.unit} → {s.last:8.1f}{s.unit}   ({'+' if (d or 0) >= 0 else ''}{(d or 0):.1f}{s.unit}, {len(s.points)} samples)")
    return 0


def cmd_storage(a, svc: RewindService) -> int:
    drives = [a.drive] if a.drive else svc.storage_drives()
    if not drives:
        print("No storage history yet.")
    for d in drives:
        r = svc.storage_report(d, a.range)
        print(r.sentence + (f"  Free: {r.free_gb:.0f} GB." if r.free_gb is not None else ""))
    return 0


def cmd_autostart(a, svc: RewindService) -> int:
    if a.state == "on":
        svc.set_autostart(True)
    elif a.state == "off":
        svc.set_autostart(False)
    print("Start monitor at sign-in:", "ON" if svc.autostart_enabled() else "OFF")
    return 0


def cmd_doctor(a, svc: RewindService) -> int:
    from rewind.diagnostics.doctor import format_doctor

    checks = svc.doctor()
    if a.json:
        import json

        print(json.dumps([c.__dict__ for c in checks], indent=2))
    else:
        print(format_doctor(checks))
    return 1 if any(c.status == "fail" for c in checks) else 0


def cmd_network(a, svc: RewindService) -> int:
    print(ENTITY_LABELS["network_adapter"])
    _entity_cmd("network_adapter", ["status", "mac"])(a, svc)
    print("\n" + ENTITY_LABELS["network_config"])
    return _entity_cmd("network_config", ["dns_servers", "gateway", "ip_address"])(a, svc)


def cmd_report(a, svc: RewindService) -> int:
    when = parse_user_datetime(a.time) if a.time else utcnow()
    res = svc.investigate(a.problem, when, a.lookback)
    print("Report written:", svc.export_report(res, a.format, Path(a.output) if a.output else None))
    return 0


def cmd_database(a, svc: RewindService) -> int:
    action = a.action or "info"
    if action == "info":
        i = svc.db_info()
        print(f"Path:             {i['path']}\nStorage used:     {i['size_bytes'] / 1e6:.1f} MB\n"
              f"Oldest snapshot:  {fmt_local(i['oldest_snapshot'])}\nSchema version:   {i['schema_version']}")
        for k, v in i["counts"].items():
            print(f"  {k:<18}{v}")
    elif action == "retention":
        print(svc.run_retention())
    elif action == "vacuum":
        svc.vacuum()
        print("Database compacted.")
    return 0


def cmd_search(a, svc: RewindService) -> int:
    for h in svc.search(a.query):
        print(f"[{h.kind}] {h.title}  {h.when}  {h.detail}")
    return 0


def cmd_monitor(a, svc: RewindService) -> int:
    from rewind.monitor.worker import MonitorWorker, SingleInstanceLock

    lock = SingleInstanceLock()
    if not lock.acquire():
        print("Another Rewind monitor is already running.", file=sys.stderr)
        return 1
    stop = threading.Event()
    try:
        print("Rewind monitor running. Press Ctrl+C to stop.")
        MonitorWorker(svc, stop).run()
    except KeyboardInterrupt:
        stop.set()
    finally:
        lock.release()
    return 0


def cmd_simulate(a, svc) -> int:
    from rewind.simulation.scenarios import SCENARIOS, default_base, demo_problem_time, run_scenario

    if a.list:
        for k, v in SCENARIOS.items():
            print(f"{k:<18} {v}")
        return 0
    target = Path(a.db) if a.db else paths.db_path(simulation=True)
    for suffix in ("", "-wal", "-shm"):
        Path(str(target) + suffix).unlink(missing_ok=True)
    sim = run_scenario(a.scenario, target)
    print(BANNER)
    print(f"Simulation '{a.scenario}' written to {target}")
    print("View it with:  rewind --sim timeline --since 3d    or    rewind-gui --sim")
    if a.scenario == "demo-slowdown":
        print(f"Then: rewind --sim investigate --problem slow_pc --time \"{fmt_local(demo_problem_time(default_base()), '%Y-%m-%d %H:%M')}\" --explain")
    return 0


def cmd_gui(a, svc) -> int:
    from rewind.ui.app import main as gui_main

    return gui_main(["--sim"] if a.sim else [])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rewind", description=f"{APP_NAME}: {TAGLINE}")
    p.add_argument("--db", help="path to a Rewind database (default: per-user data directory)")
    p.add_argument("--sim", action="store_true", help="use the simulation database (never mixed with real history)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    sev = ["info", "low", "medium", "high", "critical"]

    sub.add_parser("status").set_defaults(fn=cmd_status)
    sp = sub.add_parser("snapshot", help="take a snapshot, or list/show snapshots")
    sp.add_argument("action", nargs="?", choices=["take", "list", "show"])
    sp.add_argument("id", nargs="?", type=int)
    sp.add_argument("--kind", choices=["full", "light", "event"], default="full")
    sp.add_argument("--limit", type=int, default=30)
    sp.set_defaults(fn=cmd_snapshot)
    sp = sub.add_parser("changes")
    sp.add_argument("--since", default="today")
    sp.add_argument("--min-severity", choices=sev, default="info")
    sp.add_argument("--why", action="store_true", help="show why each change was rated")
    sp.set_defaults(fn=cmd_changes)
    sp = sub.add_parser("timeline")
    sp.add_argument("--since", default="7d")
    sp.add_argument("--min-severity", choices=sev, default="info")
    sp.add_argument("--search")
    sp.set_defaults(fn=cmd_timeline)
    sp = sub.add_parser("compare")
    sp.add_argument("a", type=int)
    sp.add_argument("b", type=int)
    sp.set_defaults(fn=cmd_compare)
    sp = sub.add_parser("investigate")
    sp.add_argument("--problem", choices=list(PROBLEM_KINDS), default="slow_pc")
    sp.add_argument("--time", help="when it started, e.g. '14:00' or '2026-08-16 14:00' (default: now)")
    sp.add_argument("--lookback", type=int, default=120, help="minutes to look back")
    sp.add_argument("--top", type=int, default=10)
    sp.add_argument("--explain", action="store_true", help="show the WHY behind each score")
    sp.add_argument("--report", choices=["html", "json", "csv", "pdf"])
    sp.add_argument("--output")
    sp.set_defaults(fn=cmd_investigate)
    for name, etype, cols in (("software", "application", ["version", "publisher"]),
                              ("services", "service", ["start_type", "executable"]),
                              ("drivers", "driver", ["version", "provider"])):
        sp = sub.add_parser(name)
        sp.add_argument("--history", metavar="NAME", help="show version/change history for matching items")
        sp.add_argument("--removed", action="store_true", help="include removed items")
        sp.set_defaults(fn=_entity_cmd(etype, cols))
    sp = sub.add_parser("startup", help="list startup entries; optionally disable/enable one (reversible)")
    sp.add_argument("--history", metavar="NAME")
    sp.add_argument("--removed", action="store_true")
    sp.add_argument("--disable", metavar="NAME", help="switch a startup entry off (nothing is deleted)")
    sp.add_argument("--enable", metavar="NAME", help="switch a startup entry back on")
    sp.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    sp.set_defaults(fn=cmd_startup)
    sp = sub.add_parser("actions", help="list or undo changes Rewind made on your request")
    sp.add_argument("action", nargs="?", choices=["list", "undo"])
    sp.add_argument("id", nargs="?", type=int)
    sp.set_defaults(fn=cmd_actions)
    sp = sub.add_parser("boot", help="boot duration history and related changes")
    sp.add_argument("--days", type=int, default=90)
    sp.set_defaults(fn=cmd_boot)
    sp = sub.add_parser("health", help="CPU/memory/boot trends")
    sp.add_argument("--range", choices=["24h", "7d", "30d", "90d"], default="7d")
    sp.set_defaults(fn=cmd_health)
    sp = sub.add_parser("storage", help="disk usage change over time")
    sp.add_argument("--drive")
    sp.add_argument("--range", choices=["24h", "7d", "30d", "90d"], default="7d")
    sp.set_defaults(fn=cmd_storage)
    sp = sub.add_parser("autostart", help="start the monitor automatically at sign-in")
    sp.add_argument("state", nargs="?", choices=["on", "off", "status"])
    sp.set_defaults(fn=cmd_autostart)
    sp = sub.add_parser("doctor", help="check every collector and prerequisite on this PC")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_doctor)
    sp = sub.add_parser("network")
    sp.add_argument("--history", metavar="NAME")
    sp.set_defaults(fn=cmd_network)
    sp = sub.add_parser("report")
    sp.add_argument("--problem", choices=list(PROBLEM_KINDS), default="slow_pc")
    sp.add_argument("--time")
    sp.add_argument("--lookback", type=int, default=120)
    sp.add_argument("--format", choices=["html", "json", "csv", "pdf"], default="html")
    sp.add_argument("--output")
    sp.set_defaults(fn=cmd_report)
    sp = sub.add_parser("database")
    sp.add_argument("action", nargs="?", choices=["info", "retention", "vacuum"])
    sp.set_defaults(fn=cmd_database)
    sp = sub.add_parser("search")
    sp.add_argument("query")
    sp.set_defaults(fn=cmd_search)
    sub.add_parser("monitor", help="run the background monitor in this console").set_defaults(fn=cmd_monitor)
    sp = sub.add_parser("simulate", help="build a simulated history (separate database)")
    sp.add_argument("--scenario", default="demo-slowdown")
    sp.add_argument("--list", action="store_true")
    sp.set_defaults(fn=cmd_simulate, no_service=True)
    sub.add_parser("gui", help="open the desktop app").set_defaults(fn=cmd_gui, no_service=True)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(paths.log_dir(), "DEBUG" if args.verbose else "INFO", console=args.verbose)
    try:
        svc = None if getattr(args, "no_service", False) else _open(args)
        try:
            return args.fn(args, svc)
        finally:
            if svc:
                svc.close()
    except (RewindError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
