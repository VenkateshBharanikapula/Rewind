# Rewind

<p align="center">
  <strong>Remember what changed. Find out why.</strong>
  <br />
  A historical system investigation tool for Windows.
</p>

---

Rewind gives your Windows PC a memory.

It records meaningful changes to your system over time, allowing you to investigate problems by looking back at what happened before they appeared.

Instead of relying on guesswork, Rewind lets you compare historical system states, trace changes, examine related events, and understand the evidence behind potential correlations.

**Rewind is not a system cleaner or an antivirus. It is a tool for understanding your system.**

---

## Why Rewind?

A computer rarely becomes unreliable without something changing.

An application gets installed. A service configuration changes. A driver is updated. A startup entry appears. Individually, these events may seem insignificant. Together, they can provide useful clues when something goes wrong.

Windows provides several tools for inspecting the current system state, but reconstructing its history across multiple system components can be difficult.

Rewind addresses that gap by maintaining a structured, searchable history of system changes.

## Capabilities

| Area | Functionality |
|---|---|
| Snapshot Engine | Scheduled and event-triggered system snapshots |
| Change Detection | Identification of added, removed, and modified items |
| Historical Storage | Version-aware storage that avoids duplicating unchanged records |
| Timeline | Chronological grouping of related system events |
| Correlation Engine | Identification and ranking of potentially related changes |
| Investigation | Guided analysis and before/after comparisons |
| Significance Analysis | INFO-to-CRITICAL classifications with explanations |
| System History | Applications, services, startup, drivers, processes, and hardware metrics |
| Reports | HTML, JSON, CSV, and PDF exports |
| Search | Search across historical records |
| Diagnostics | Collector diagnostics and system health information |

## Investigation, Not Guesswork

Rewind is designed around evidence rather than assumptions.

Every investigated change has historical context. Related events can be grouped into activities, and correlation scores include explanations of the factors behind them.

Rewind does not claim that a correlation proves causation. It helps narrow down what deserves investigation.

## Desktop Experience

Rewind includes a PySide6 desktop application and a command-line interface.

The desktop application provides:

- Historical system dashboards.
- Timeline and change exploration.
- Guided investigation.
- Snapshot browsing and comparison.
- Security and diagnostics views.
- Global search.
- Dark and light themes.
- Background data loading and system tray support.

## Privacy by Design

Rewind is local-first.

System history is stored on the computer being monitored. No cloud account, telemetry service, or external history server is required.

Rewind does not collect file contents, browsing history, keystrokes, screenshots, or clipboard contents. Environment-variable values identified by sensitive names such as `TOKEN`, `KEY`, and `PASSWORD` are excluded from storage.

The application is read-only by default. Optional startup-management operations require confirmation and support undo.

See [Privacy](docs/privacy.md) and [Security](docs/security.md).

---

## Installation

**Requirements**

- Windows 10 or Windows 11
- Python 3.12+
- pip

Clone the repository:

```powershell
git clone https://github.com/YOUR-USERNAME/rewind.git
cd rewind
```

Create and activate a virtual environment:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
```

Install the application and development dependencies:

```powershell
pip install -e ".[gui,service,dev]"
```

## Getting Started

### Try the simulation

Rewind includes a scripted demonstration that uses a separate database, keeping simulated activity isolated from real system history.

```powershell
rewind simulate --scenario demo-slowdown
rewind-gui --sim
```

### Monitor your system

Create an initial snapshot:

```powershell
rewind snapshot
```

Start monitoring:

```powershell
rewind monitor
```

Launch the desktop application:

```powershell
rewind-gui
```

### Investigate changes

```powershell
rewind changes --since 7d
rewind doctor
rewind boot
rewind health --range 30d
rewind storage
```

Generate an investigation report:

```powershell
rewind investigate --problem slow_pc --time "14:00" --explain --report html
```

## Architecture

Rewind is built as a modular Python application.

```text
src/rewind/
├── actions/        # System actions and undo
├── cli/            # Command-line interface
├── collectors/     # System information collection
│   └── windows/    # Windows-specific collectors
├── config/         # Application settings
├── core/           # Shared infrastructure
├── correlation/    # Event correlation
├── database/       # SQLite persistence
├── diagnostics/    # System diagnostics
├── diff/           # Change detection
├── domain/         # Domain models
├── history/        # Historical data management
├── incidents/      # Investigation workflows
├── monitor/        # Background monitoring
├── normalization/  # Data normalization
├── reports/        # Report generation
├── search/         # Historical search
├── services/       # Shared application services
├── significance/   # Change scoring
├── simulation/     # Demonstration scenarios
├── snapshots/      # Snapshot engine
├── timeline/       # Timeline construction
├── ui/             # PySide6 application
└── windows/        # Windows integration

tests/
├── fixtures/
├── integration/
├── simulation/
├── ui/
├── unit/
└── windows/

docs/
scripts/
migrations/
```

### Technology

- Python 3.12+
- PySide6 / Qt
- SQLite
- Windows APIs and WMI
- Python dataclasses
- unittest / pytest
- PyInstaller

## Development

Run the test suite:

```powershell
python -m unittest discover -s tests -t .
```

Or:

```powershell
pytest
```

Windows-specific live collector tests are located in `tests/windows/`.

Build the executable:

```powershell
scripts\build_exe.ps1
```

## Current Status

**Version 0.5**

Version 0.5 focuses on application performance, responsiveness, and diagnostics.

Notable improvements include:

- Virtualized lists and cached rendering.
- Background data loading with per-thread database connections.
- Lazy screen initialization.
- Demand-driven sensor collection.
- New Security and Diagnostics screens.
- Improved loading, empty, and error states.
- GUI benchmarking and screenshot utilities.
- Real-Qt UI regression tests.

See [Performance Analysis](docs/perf/analysis.md) for implementation details.

### Known Limitations

- Correlation scores indicate relationships, not proven causes.
- Changes are timestamped using Windows events when available; otherwise, the first observation time is used.
- Hardware temperature readings depend on compatible sensor availability.
- Registry watchers are supplementary; periodic reconciliation remains the source of truth.
- Authenticode signature verification is not implemented.
- Windows collector and GUI behaviour require validation across different hardware and Windows configurations.
- The application uses the built-in SQLite module and dataclasses rather than SQLAlchemy or Pydantic.
- An executable build script is available, but a complete installer/MSIX package is not included.

## Documentation

Technical documentation is maintained in [`docs/`](docs/).

Topics include architecture, database design, snapshot processing, change detection, correlation, significance scoring, Windows collectors, security, privacy, UI design, and testing.

---

<p align="center">
  <strong>Rewind</strong>
  <br />
  Your system has a history. Now you can explore it.
</p>
