# Rewind
### Remember what changed. Understand what happened.

**Rewind** is a lightweight, local-first Windows system monitoring and historical investigation tool. It maintains a structured history of meaningful system changes, helping you understand what changed, when it changed, what was different before, and which other events occurred around the same time.

When your PC starts behaving unexpectedly, Rewind helps you investigate the changes that may be related to the problem.

Rather than claiming to identify a definitive root cause, Rewind collects system evidence, identifies relationships between events, and ranks potential correlations. Every significance score includes a transparent **"Why?"** explanation so you can understand how it was calculated.

**Current version:** `0.5`  
**Platform:** Windows 10 / Windows 11  
**Python:** 3.12+

---

## Overview

Rewind continuously builds a historical record of relevant system activity using scheduled snapshots, event-triggered collection, and change detection.

Its goal is simple: make it easier to understand how your system has evolved over time and investigate what might have caused unexpected behaviour.

### Key capabilities

- **Automated system snapshots:** Captures lightweight snapshots every 10 minutes, full snapshots every 45 minutes, and additional snapshots triggered by relevant system events.
- **Efficient historical storage:** Avoids repeatedly storing unchanged items. New versions are recorded when an item changes.
- **Change detection:** Identifies added, removed, and modified system components.
- **Readable change descriptions:** Converts technical differences into understandable descriptions, such as *"XYZUpdater changed from manual startup to automatic startup."*
- **Change significance analysis:** Classifies changes from INFO to CRITICAL, with an explanation for every score.
- **Event correlation:** Groups related changes into higher-level activities, such as application installations, to make investigation easier.
- **Historical timeline:** Provides a chronological view of system activity and related events.
- **Guided investigation:** Helps investigate unexpected system behaviour through the **Why Is My PC Different?** workflow.
- **Before-and-after comparison:** Makes it possible to examine previous and current system states.
- **Snapshot explorer:** Browse and inspect previously recorded system snapshots.
- **Search and reporting:** Search historical records and export reports in HTML, JSON, CSV, and PDF formats.
- **Multiple interfaces:** Provides both a command-line interface (CLI) and a PySide6 desktop application with system tray support.
- **Simulation mode:** Includes scripted demonstration scenarios using a separate simulation database, keeping demo activity isolated from real system history.

---

## What's New

### Version 0.5 — Performance, Reliability & Diagnostics

Version 0.5 focuses on improving application responsiveness, reducing unnecessary work, and strengthening the overall desktop experience.

Key improvements include:

- Resolved recursive button `sizeHint` calculations that could affect GUI responsiveness.
- Introduced list virtualization to improve performance when displaying large datasets.
- Moved data loading away from the GUI thread.
- Introduced per-thread database connections for safer background data operations.
- Implemented lazy screen initialization to reduce unnecessary startup work.
- Added rendering optimizations and caching.
- Introduced demand-driven sensor collection.
- Added dedicated Security and Diagnostics screens.
- Improved loading, empty, and error states throughout the interface.
- Added GUI benchmarking tools independent of the Rewind application.
- Added screenshot automation and import-maintenance utilities.
- Introduced real-Qt UI regression tests under `tests/ui`.

Performance investigation and implementation details are documented in [`docs/perf/analysis.md`](docs/perf/analysis.md).

### Version 0.4 — Modern Desktop Experience

- Introduced a complete dark and light theme system.
- Added five accent colour options.
- Implemented animated theme transitions.
- Redesigned application navigation with an icon-based layout.
- Added global search with live suggestions.
- Connected the Settings interface to application functionality.
- Introduced animated controls and notification toasts.
- Improved full-window layout behaviour, including maximized window handling.
- Added remembered window dimensions.
- Enabled live configuration updates for the running monitor.

### Version 0.3 — Navigation & User Experience

- Redesigned navigation with a scrollable, keyboard-friendly interface.
- Introduced a centralized History hub.
- Added global search using `Ctrl+K`.
- Implemented Tooltip Mode.
- Redesigned What Changed, Timeline, Investigate, Snapshots, and Reports screens.
- Added master-detail browsers for Software, Services, Startup, Drivers, and Network.
- Removed the previous beta designation.

### Version 0.2 — System History & Monitoring

- Introduced Health History for CPU, memory, boot, and storage trends.
- Added Boot History for investigating slower startup times.
- Introduced process tracking using process names and CPU/memory usage.
- Integrated process information into change correlation.
- Added optional startup application enable/disable actions with confirmation and undo support.
- Added one-click monitor startup and start-at-sign-in functionality.
- Introduced `rewind doctor` for collector diagnostics.
- Redesigned What Changed, Timeline, and Startup screens.
- Added CPU temperature readings when a supported sensor source is available, such as LibreHardwareMonitor, OpenHardwareMonitor, or ACPI.
- Added top-process reporting.
- Moved snapshot operations into background execution to prevent the desktop interface from freezing.

---

## What Rewind Is Not

Rewind is designed for historical system visibility and investigation. It is not intended to replace dedicated system administration or security software.

It is not:

- An antivirus or endpoint protection solution.
- A system cleaner or performance optimizer.
- A replacement for Windows Task Manager.
- A backup solution or replacement for Windows System Restore.
- A dedicated hardware monitoring application.

Rewind operates in a **read-only manner by default**. Optional startup management features can modify startup configuration, but require confirmation and provide an undo mechanism.

Rewind is intended to help you understand system changes, not automatically repair or modify your computer.

---

## Privacy & Security

Rewind follows a local-first design. System history is stored locally on your computer.

### Privacy principles

- No cloud-based storage.
- No user account required.
- No telemetry or activity tracking.
- Does not collect file contents.
- Does not read browsing history.
- Does not capture keystrokes.
- Does not collect screenshots or clipboard contents.
- Environment-variable values associated with potentially sensitive names, such as `TOKEN`, `KEY`, and `PASSWORD`, are excluded from storage.

Rewind is designed to collect relevant system metadata rather than personal content.

For additional details, see:

- [`docs/privacy.md`](docs/privacy.md)
- [`docs/security.md`](docs/security.md)

---

## Installation

### Requirements

- Windows 10 or Windows 11
- Python 3.12 or newer
- pip
- Git (optional, for cloning the repository)

### 1. Clone the repository

```powershell
git clone https://github.com/YOUR-USERNAME/rewind.git
cd rewind
```

Replace `YOUR-USERNAME` with the GitHub account that hosts the repository.

### 2. Create a virtual environment

```powershell
py -3.12 -m venv .venv
```

### 3. Activate the environment

```powershell
.venv\Scripts\activate
```

### 4. Install dependencies

```powershell
pip install -e ".[gui,service,dev]"
```

---

## Getting Started

The recommended approach is to try the simulation before enabling real system monitoring.

### 1. Run the demonstration

Start a predefined simulation scenario:

```powershell
rewind simulate --scenario demo-slowdown
```

Launch the desktop application in simulation mode:

```powershell
rewind-gui --sim
```

Alternatively, explore the simulated timeline through the CLI:

```powershell
rewind --sim timeline --since 3d
```

Simulation data is stored separately from real system history.

### 2. Start real system monitoring

Once you are ready to use Rewind with your actual system:

**Create the initial snapshot:**

```powershell
rewind snapshot
```

**Start the monitoring process:**

```powershell
rewind monitor
```

**Launch the desktop application:**

```powershell
rewind-gui
```

### 3. Explore system history

View recent changes:

```powershell
rewind changes --since 7d
```

Investigate a potential performance issue:

```powershell
rewind investigate --problem slow_pc --time "14:00" --explain --report html
```

Check collector availability and system diagnostics:

```powershell
rewind doctor
```

Explore additional system information:

```powershell
rewind boot
rewind health --range 30d
rewind storage
```

### 4. Manage startup applications

Rewind supports optional startup application management.

For example:

```powershell
rewind startup --disable "Discord"
```

The operation requires confirmation. An action can be reversed using:

```powershell
rewind actions undo <id>
```

### 5. Enable automatic startup

Configure Rewind to start monitoring when you sign in:

```powershell
rewind autostart on
```

---

## Background Monitoring

Rewind supports multiple approaches to running its monitoring process.

### Scheduled Task

For a simple background setup, use:

```powershell
rewind monitor
```

Alternatively, use the provided PowerShell script:

```powershell
scripts\start-monitor.ps1
```

The script launches the monitor in the background through a Windows Scheduled Task.

### Windows Service

Rewind also includes Windows Service support using `pywin32`.

Run the following commands from an elevated PowerShell session:

**Install the service:**

```powershell
python -m rewind.windows.service install
```

**Start the service:**

```powershell
python -m rewind.windows.service start
```

Administrative privileges and the required Windows service dependencies are necessary.

---

## Running Tests

Rewind includes unit, integration, simulation, UI, and Windows-specific tests.

Run the complete test suite using Python's built-in unittest framework:

```powershell
python -m unittest discover -s tests -t .
```

Alternatively, use pytest:

```powershell
pytest
```

If running directly from the source tree without installing the package, configure `PYTHONPATH`:

```powershell
$env:PYTHONPATH = "src"
```

Windows-specific live collector tests are located in:

```text
tests/windows/
```

These tests are intended to run on Windows and may be skipped on unsupported platforms.

---

## Project Structure

Rewind follows a modular architecture that separates data collection, processing, historical storage, analysis, and presentation.

```text
rewind/
│
├── docs/                    # Architecture, design, and technical documentation
│   └── perf/                # Performance investigation and benchmarks
│
├── migrations/              # Database migration documentation
│
├── scripts/                 # Development, testing, and build utilities
│
├── src/
│   └── rewind/
│       ├── actions/         # Reversible system actions
│       ├── cli/             # Command-line interface
│       ├── collectors/      # System information collectors
│       │   └── windows/     # Windows-specific collectors
│       ├── config/          # Application configuration
│       ├── core/            # Shared infrastructure and utilities
│       ├── correlation/     # Event correlation engine
│       ├── database/        # SQLite storage and migrations
│       ├── diagnostics/     # System and collector diagnostics
│       ├── diff/            # Change detection and comparison
│       ├── domain/          # Domain models
│       ├── history/         # Historical storage and boot history
│       ├── incidents/       # Guided investigation
│       ├── monitor/         # Background monitoring
│       ├── normalization/   # Data normalization
│       ├── reports/         # Report generation and export
│       ├── search/          # Historical search
│       ├── services/        # Shared application services
│       ├── significance/    # Change significance scoring
│       ├── simulation/      # Simulated system scenarios
│       ├── snapshots/       # Snapshot engine
│       ├── timeline/        # Timeline and event grouping
│       ├── ui/              # PySide6 desktop interface
│       └── windows/         # Windows integration and utilities
│
├── tests/
│   ├── fixtures/            # Shared test fixtures
│   ├── integration/         # Integration tests
│   ├── simulation/          # Simulation tests
│   ├── ui/                  # Desktop UI tests
│   ├── unit/                # Unit tests
│   └── windows/             # Windows-specific tests
│
├── .gitignore
├── README.md
├── pyproject.toml
├── requirements.txt
└── requirements-dev.txt
```

---

## Technical Implementation

The application uses a modular Python architecture with SQLite for persistent historical storage.

Key implementation choices include:

- **Language:** Python 3.12+
- **Desktop framework:** PySide6 / Qt
- **Database:** SQLite using Python's built-in `sqlite3` module
- **Data modelling:** Python dataclasses
- **System integration:** Windows-specific collectors and utilities
- **Packaging:** PyInstaller
- **Testing:** unittest, pytest, and Qt-based UI regression tests

The data access layer is organized around `database/repository.py`, keeping SQL operations centralized and making future database changes easier to manage.

The application exposes shared services used by both the command-line interface and desktop application.

---

## Known Limitations

Rewind is actively developed. The following limitations are important when evaluating the current release.

### Testing and platform validation

The project has been developed and unit/integration-tested using Linux-based development environments, mock collectors, simulated registry data, and the simulation engine.

The documented baseline includes:

- 161 unit and integration tests.
- 28 additional tests that run in environments with PySide6 installed.

The live Windows collectors and complete desktop application still require further real-world validation. Initial setup and platform-specific adjustments may be necessary.

Windows collector tests can be run with:

```powershell
python -m unittest discover -s tests/windows -t .
```

### Database implementation

The current data layer uses Python's built-in `sqlite3` module and dataclasses rather than SQLAlchemy or Pydantic.

SQL operations are centralized in `database/repository.py`, keeping the implementation relatively self-contained.

### Change timing

Rewind determines when a change occurred using available Windows event information whenever possible.

For events without a reliable timestamp, the recorded time represents when Rewind first observed the change, rather than necessarily the exact time the change happened.

### System event monitoring

Registry watchers can trigger additional snapshots, but they are not treated as the definitive source of system state.

Periodic reconciliation remains the primary mechanism for maintaining an accurate historical record.

### Hardware information

CPU temperature readings depend on the availability of a supported sensor source. Some systems may not expose temperature information.

### Security metadata

Authenticode signature verification is not currently implemented.

The `signed` field is populated only for drivers using available WMI information.

### Desktop interface validation

The UI has been redesigned using the reference layouts documented in [`docs/ui-design.md`](docs/ui-design.md).

Additional real-world rendering and interaction validation is still needed across Windows configurations.

### Packaging

A PyInstaller build script is provided:

```powershell
scripts\build_exe.ps1
```

A complete Windows installer or MSIX distribution package is not currently included.

---

## Documentation

Additional technical documentation is available in the [`docs/`](docs/) directory.

Topics include:

- System architecture
- Database design
- Snapshot and diff engines
- Windows collectors
- Event correlation
- Change significance
- Privacy and security
- UI architecture and design
- Testing and development
- Performance analysis

---

## Project Philosophy

Rewind is built around three principles:

**1. Historical visibility**

A system's current state rarely explains everything. Understanding previous states and the changes between them can provide valuable context.

**2. Transparent investigation**

A correlation score should never be treated as an unexplained conclusion. Rewind aims to show the evidence behind its assessments.

**3. Local-first privacy**

System history should remain under the user's control, stored locally rather than transmitted to a cloud service.

---

## License

No open-source license has been specified yet. All rights are reserved by the copyright holder unless and until a license is added.

---

**Rewind — Remember what changed. Understand what happened.**
