# Architecture

```
Windows → Collectors → (Normalizer) → Repository/SQLite → Snapshot engine
        → Diff → Significance → Timeline/Grouping → Correlation → Investigation → Reports
                         ↑ all read through services/facade.py ↑
                         CLI · PySide6 GUI · tray · monitor worker
```

**Rule:** only `collectors/` and `windows/` import Windows modules. The GUI and CLI talk to `RewindService`.

| Decision | Why | Trade-off | Alternative |
|---|---|---|---|
| Monitor worker and GUI are separate processes sharing SQLite (WAL) | GUI can close while monitoring continues | Needs careful locking (short write transactions, busy timeout) | Single process with threads |
| Entities + immutable versions | Unchanged data stored once; “state at time T” is a range query | Reads need a join | Full copy per snapshot (bloat) |
| Rule-based, explainable significance and correlation | Every score has reasons | Hand-tuned weights | ML scoring (opaque) |
| Registry/WMI/Task Scheduler/Event Log via documented interfaces | Supportable, no hacks | PowerShell used for drivers/tasks (slower) | COM directly via pywin32 |
| Events + periodic reconciliation | Events are timely, polling is complete | Two code paths | Polling only |
| Activity groups computed at read time | Always consistent with current rules | Recomputed per view | Persisted groups |

Key invariants:
1. A failed or partial collector means **unknown**, never **removed**.
2. The first successful collection of a type is a **baseline** and reports no changes.
3. A snapshot is `complete` only if every collector succeeded; otherwise `partial`/`failed`, with per-collector reasons.
4. Simulated data lives in `simulation.db` (`meta.simulation=1`) and is bannered everywhere.
