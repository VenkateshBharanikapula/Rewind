# Rewind — Remember what changed.  (v0.5)

Rewind keeps a lightweight, local history of **meaningful changes** on your Windows PC, so when something
goes wrong you can see *what changed, when, what was different before, and what else changed around the same time*.

It never claims to find "the cause". It collects evidence and ranks **correlations** — with a visible explanation
(“WHY?”) for every score.

## What it does

- Snapshots your machine on a schedule (light every 10 min, full every 45 min, plus event-triggered).
- Stores history compactly: an unchanged item is never copied again; only changed items get a new version.
- Detects **added / removed / modified** items and writes them as sentences
  (“XYZUpdater changed from manual startup to automatic startup.”).
- Scores every change INFO → CRITICAL with an explanation.
- Builds a timeline where related changes fold into one activity (“Application installation: XYZ Cleaner”).
- **What changed?** screen, **Why is my PC different?** guided investigation, before/after view, snapshot explorer.
- Reports as HTML, JSON, CSV and PDF. Search across everything. CLI + desktop app + tray.
- Simulation mode with a scripted demo (clearly labelled, stored in a separate database).
- **New in 0.5:** performance and responsiveness overhaul (root-cause analysis in `docs/perf/analysis.md`): fixed the button `sizeHint` recursion, virtualised lists, off-thread data loading with per-thread database connections, lazy screens, cached rendering, demand-driven sensors; new Security and Diagnostics screens; loading/empty/error states everywhere; `rewind`-independent GUI benchmark, screenshot and import-tidy tools; real-Qt UI regression tests (`tests/ui`).
- **New in 0.4:** complete dark/light theme system with five accent colours and a cross-fading rebuild, redesigned icon navigation, pill search with live suggestions, fully wired Settings, animated controls and toasts, flush full-window layout (fixes the compact maximized window), remembered window size, live settings for the running monitor.
- **New in 0.3:** clearer, scrollable, keyboard-friendly navigation with a History hub and global search (Ctrl+K); working Tooltip Mode; redesigned What Changed, Timeline, Investigate, Snapshots, Reports and master-detail browsers for Software/Services/Startup/Drivers/Network; "beta" label removed.
- **New in 0.2:** Health History (CPU/memory/boot/storage trends with change markers), Boot History (slower-boot analysis),
  process tracking (names + CPU/memory only) feeding the correlation score, optional reversible **startup enable/disable**
  with undo, one-click monitor start + start-at-sign-in, `rewind doctor` diagnostics, card-based What Changed / Timeline /
  Startup screens, live CPU temperature when a sensor source exists (LibreHardwareMonitor/OpenHardwareMonitor or ACPI),
  top-processes tables, snapshots that run in the background so the window never freezes.

## What it is not

Not antivirus, not a cleaner, not a Task Manager, not backup/System Restore, not a hardware monitor.
Rewind is **read-only by default** and never changes your system.

## Privacy

Everything stays on your PC. No cloud, no account, no telemetry. It does not read file contents, browsing history,
keystrokes, screenshots or the clipboard. Environment-variable values whose names look secret
(`*TOKEN*`, `*KEY*`, `*PASSWORD*` …) are never stored. See `docs/privacy.md`.

## Install & run (Windows 10/11, Python 3.12+)

```powershell
cd rewind
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[gui,service,dev]"

# try the demo first (separate simulation database — safe)
rewind simulate --scenario demo-slowdown
rewind-gui --sim                       # or:  rewind --sim timeline --since 3d

# real use
rewind snapshot                        # takes the baseline snapshot
rewind monitor                         # leave running (or see "Background service")
rewind-gui                             # desktop app
rewind changes --since 7d
rewind investigate --problem slow_pc --time "14:00" --explain --report html
rewind doctor                          # checks every collector on THIS PC - run this first if anything looks empty
rewind boot ; rewind health --range 30d ; rewind storage
rewind startup --disable "Discord"     # asks first; undo with: rewind actions undo <id>
rewind autostart on                    # start the monitor at sign-in
```

Run the tests: `python -m unittest discover -s tests -t .` (set `PYTHONPATH=src` if not installed) or `pytest`.
Windows-only live tests are in `tests/windows` and are skipped on other systems.

## Background service

- Quick: `rewind monitor` (or `scripts\start-monitor.ps1`, which launches it hidden at sign-in via a Scheduled Task).
- Proper Windows Service (admin prompt, needs `pywin32`): `python -m rewind.windows.service install`, then `start`.

## Layout

```
src/rewind/
  core/ config/ domain/ database/ collectors/ (windows/) normalization/ snapshots/ diff/
  significance/ timeline/ correlation/ incidents/ reports/ search/ monitor/ windows/
  simulation/ services/ (facade used by CLI+UI) cli/ ui/
tests/{unit,integration,windows,simulation,fixtures}   docs/   scripts/   migrations/
```

## Known limitations (please read)

- Written and unit/integration-tested on Linux with mock collectors, fake registries and the simulator
  (161 tests; 28 more run where PySide6 is installed). **The live Windows collectors (`tests/windows`) and the PySide6 GUI have not been run by the author** —
  expect first-run fixes on a real PC. Start with `python -m unittest discover -s tests/windows -t .`.
- The data layer uses Python's built-in `sqlite3` + dataclasses (not SQLAlchemy/Pydantic as the original brief
  suggested), because the build environment had no package access. All SQL lives in `database/repository.py`, so a swap is local.
- Timing precision: a change is timed from Windows events when available (service install, MSI install/uninstall),
  otherwise from when Rewind first *observed* it.
- The GUI was redesigned to follow reference screenshots (see `docs/ui-design.md`). It has **not been rendered or run by the author** (no Qt available in the build environment); expect layout fixes on first run.
- Registry watchers trigger extra snapshots but are only a hint; periodic reconciliation is the source of truth.
- Authenticode signature checking is not performed; `signed` is only populated for drivers (from WMI).
- Packaging: `scripts\build_exe.ps1` (PyInstaller). A full installer/MSIX is not included.
