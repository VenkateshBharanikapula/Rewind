# Performance analysis (v0.5)

## What was measured, where, and what that means
Two environments, stated plainly so nothing is over-claimed:

* **Sandbox (Linux, no Qt) - measured here:** the whole data layer on a realistic synthetic history (240 snapshots over 30 days,
  ~1 500 tracked items, 9 000 metrics, 14.9 MB database) using `scripts/bench_backend.py`.
* **Your Windows 11 PC - measured by you (audit report):** 129 tests pass in ~21 s including the live Windows collectors; doctor timings
  (drivers ≈ 4.2 s, scheduled tasks ≈ 3.7 s, processes ≈ 3.6 s, services ≈ 0.9 s); your database was 0.8 MB with 3 snapshots.
* **GUI timings are NOT measured in this document.** No Qt exists in the build sandbox. `scripts/gui_bench.py` (below) measures them on
  your machine; run it before and after and compare. Anything labelled "expected" is reasoning, not a measurement.

## Finding 1 - the database is not the bottleneck
Every call the GUI makes completes in well under 50 ms even on a 15 MB / 30-day history (table below). Your own 0.8 MB database is
smaller still. Freezes therefore come from what the GUI thread does *around* the data, not from SQLite.

| call | before ms | before SQL | after ms | after SQL |
|---|---:|---:|---:|---:|
| `status()` | 0.3 | 6 | 0.3 | 6 |
| `hub_stats()` | 0.4 | 10 | 0.5 | 10 |
| `what_changed(7d)` | 2.1 | 1 | 2.4 | 1 |
| `timeline(7d)` | 2.2 | 2 | 2.4 | 2 |
| `timeline(30d)` | 8.6 | 2 | 9.7 | 2 |
| `entities(application)` | 1.9 | 1 | 2.0 | 1 |
| `entities(service)` | 1.4 | 1 | 1.6 | 1 |
| `entity_history(app)` | 1.9 | 4 | 2.1 | 4 |
| `snapshots(300)` | 1.2 | 1 | 1.4 | 1 |
| `snapshot_state(latest)` | 5.4 | 2 | 5.7 | 2 |
| `compare_snapshots(first,last)` | 13.3 | 6 | 14.1 | 6 |
| `search('update')` | 1.6 | 3 | 1.4 | 3 |
| `boot_analysis()` | 0.8 | 3 | 0.9 | 3 |
| `health_series(30d)` | 7.9 | 8 | 8.4 | 8 |
| `storage_report(7d)` | 2.5 | 5 | 2.8 | 5 |
| `investigate(slow_pc,3d ago)` | 22.8 | 764 | 16.3 | 46 |
| `take_snapshot(full, ~1500 items)` | 40.1 | 0 | 37.4 | 0 |

The only real backend defect found: `investigate()` issued **764 SQL statements** (one query per process name per change); it now issues
**46** (single prefix query + cache). Other differences are measurement noise. Snapshot persistence (the time the monitor holds the
database write lock) is ~40 ms with the simulator; real collection on Windows is dominated by PowerShell collectors (seconds), which
already run in parallel in the runner and - since this release - never on the GUI thread.

## Finding 2 - causes of freezing/lag found in the Qt layer (root-cause list)
| # | Cause | Evidence | Fix |
|---|---|---|---|
| 1 | **`Btn.sizeHint()` → `minimumSizeHint()` → `sizeHint()` recursion.** `QPushButton::minimumSizeHint()` calls `sizeHint()`. Every layout pass on every button raised `RecursionError` (1000 Python frames unwound, traceback printed). | code reading + reproduced by the rule test; matches the bug you reported | `sizeHint` computed from font metrics only; `minimumSizeHint` returns it. Test: `test_btn_sizehint_never_calls_minimumsizehint` + real-Qt test. |
| 2 | **Hundreds of card widgets per list.** What Changed/Timeline built up to 400 `ChangeCard` widgets (~15 child widgets each) synchronously. | code reading | Virtualised `QListView` + delegate: only visible rows are painted; 20 000 rows cost ≈ 20. Detail pane replaces inline expansion. |
| 3 | **Per-label stylesheets.** Every `Text` called `setStyleSheet`; Qt builds and polishes a style object per widget. | code reading (hundreds of labels per screen) | One global rule per colour role via a dynamic property. Test forbids `setStyleSheet` in `Text`. |
| 4 | **Opacity effect on whole pages.** `QGraphicsOpacityEffect` over a complex page forces off-screen re-rendering each frame during the 220 ms fade. | code reading | Page switches are instant; loading is shown by skeletons, not by blocking. |
| 5 | **Decorative art repainted every frame.** `ArtPainter.dots` drew ~4 000 ellipses per repaint (also during hover animation). | code reading | Card background + art cached in a pixmap per (size, theme); hover redraws only the 1-px border. |
| 6 | **All 24 screens built at startup.** | code reading | Lazy factories: a screen is built on first visit. |
| 7 | **Queries, snapshots, retention, vacuum, report/PDF export, diagnostics and startup toggles on the GUI thread.** | code reading + AST audit | `ui/aio.py`: worker pool, one SQLite connection per worker, results delivered by a queued slot, generation tokens drop stale results. AST test fails if a screen's `refresh()` touches the service directly or a heavy call runs outside a worker. |
| 8 | **Shared SQLite connection (`check_same_thread=False`).** Background threads could use the GUI connection. | code reading | `check_same_thread=True` (cross-thread use fails loudly); `RewindService.clone()` for workers; UI connection waits ≤ 1.5 s for the monitor's write lock instead of 8 s. |
| 9 | **Sensors polled for screens that don't show them** (nvidia-smi subprocess, PowerShell temperature probe, process enumeration) and polling while the window was hidden/minimised. | code reading; your doctor output shows these probes cost seconds of CPU | Demand-driven sampling (`screen.needs`), paused when hidden or minimised. |
| 10 | **Animations restarted every second** for unchanged gauge/bar values. | code reading | No-op when the value is unchanged. |
| 11 | **Search suggestions queried the database on each keystroke on the GUI thread.** | code reading | Debounced, off-thread, stale-guarded. |

## Practical targets (what "responsive" means here) and how they are checked
| Target | Check |
|---|---|
| GUI thread never blocked > 100 ms by Rewind's own work | `StallWatchdog` (REWIND_PROFILE=1), `gui_bench.py`, static rules |
| Navigation call returns < 300 ms warm, < 1.5 s cold (screen construction) | `gui_bench.py`, `test_navigation_latency_budget` (2 s / 0.5 s CI budgets) |
| Data appears < 250 ms on a typical history (skeleton after 150 ms) | `gui_bench.py` "time to data" |
| Background snapshot never stalls the event loop | `gui_bench.py` "longest event-loop gap while it ran" |
| Idle CPU hidden ≈ 0 | `gui_bench.py` idle CPU visible vs hidden |
| Lists scale to 20 000 rows | `test_virtualised_change_list_handles_thousands_of_rows` |

## How to measure on your PC
```powershell
$env:PYTHONPATH="src"
python scripts\gui_bench.py --out docs\perf\gui-after.json        # simulated history, offscreen
python scripts\gui_bench.py --real --out docs\perf\gui-real.json  # your real database, real window
$env:REWIND_PROFILE="1"; rewind-gui                              # logs stalls/spans to the Rewind log
python scripts\screenshots.py                                      # docs\screenshots\*.png, dark+light
```
To get the *before* numbers for comparison, check out the previous zip, run the same `gui_bench.py`, and keep both JSON files.

## Known remaining limits (honest list)
* **Boot duration needs more rights than a standard user has.** Your doctor run shows the Diagnostics-Performance log is "Access is
  denied". Run Rewind once as administrator after a restart (or add your account to *Event Log Readers*) to import boot times.
* Windows collectors that call PowerShell (drivers, scheduled tasks) take seconds by nature; they run in parallel and off the GUI thread.
* Theme/size changes rebuild the UI (a short cross-fade covers it); screens are rebuilt lazily afterwards.
