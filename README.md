# Rewind

**Remember what changed. Understand what happened.**

Rewind is a local-first Windows system monitoring and investigation tool that maintains a historical record of meaningful system changes.

When your PC becomes slow, behaves unexpectedly, or develops a problem, Rewind helps you investigate its history. Compare system states, examine individual changes, explore related events, and understand what happened around the time a problem appeared.

Rewind doesn't pretend to identify the definitive cause of a problem. Instead, it collects evidence, identifies correlations, and explains why particular changes may be significant.

**Version:** 0.5  
**Platform:** Windows 10 / 11  
**Python:** 3.12+

---

## Features

### System History
- Scheduled lightweight snapshots every 10 minutes and full snapshots every 45 minutes.
- Additional snapshots triggered by relevant system events.
- Version-aware storage that avoids repeatedly storing unchanged items.
- Historical records of system configuration and activity.

### Change Detection
- Detects added, removed, and modified system components.
- Converts technical differences into readable descriptions.
- Compares previous and current system states.
- Assigns significance levels from INFO to CRITICAL.

### Investigation & Correlation
- Groups related changes into meaningful activities.
- Builds a chronological timeline of system events.
- Provides guided investigation through **Why Is My PC Different?**
- Displays explanations behind correlation and significance scores.
- Supports before-and-after comparisons.

### System Monitoring
- Software and application tracking.
- Windows services and startup configuration.
- Drivers and network information.
- Process tracking using process names and CPU/memory usage.
- CPU, memory, boot, and storage history.
- Boot performance analysis.
- CPU temperature readings when supported sensor sources are available.

### Desktop & CLI
- PySide6 desktop application.
- Command-line interface.
- System tray support.
- Dark and light themes with five accent colours.
- Global search with live suggestions.
- Background data loading and virtualized lists.
- HTML, JSON, CSV, and PDF report exports.

### Additional Tools
- Diagnostics through `rewind doctor`.
- Optional startup management with confirmation and undo.
- Automatic monitoring at sign-in.
- Simulation mode with isolated demonstration data.
- PyInstaller-based executable build script.

---

## Screenshots

*Application screenshots can be added here as the desktop interface is documented.*

---

## Installation

### Requirements

- Windows 10 or Windows 11
- Python 3.12+
- pip

### 1. Clone the repository

```powershell
git clone https://github.com/YOUR-USERNAME/rewind.git
cd rewind
```

### 2. Create and activate a virtual environment

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

```powershell
pip install -e ".[gui,service,dev]"
```

---

## Quick Start

It is recommended to try simulation mode before collecting real system history.

### Try the simulation

```powershell
rewind simulate --scenario demo-slowdown
rewind-gui --sim
```

Simulation mode uses a separate database and does not mix demonstration data with real system history.

### Start monitoring

Create an initial system snapshot:

```powershell
rewind snapshot
```

Start the monitor:

```powershell
rewind monitor
```

Launch the desktop application:

```powershell
rewind-gui
```

### Investigate system activity

View recent changes:

```powershell
rewind changes --since 7d
```

Investigate a potential performance issue:

```powershell
rewind investigate --problem slow_pc --time "14:00" --explain --report html
```

Check system collector diagnostics:

```powershell
rewind doctor
```

Explore boot, health, and storage history:

```powershell
rewind boot
rewind health --range 30d
rewind storage
```

### Startup management

Disable a startup application:

```powershell
rewind startup --disable "Discord"
```

Undo a previous action:

```powershell
rewind actions undo <id>
```

Startup management requires confirmation.

---

## Background Monitoring

Rewind supports both background execution and Windows Service integration.

**Background monitoring:**

```powershell
rewind monitor
```

A helper script is also available:

```powershell
scripts\start-monitor.ps1
```

**Windows Service:**

Run PowerShell as Administrator:

```powershell
python -m rewind.windows.service install
python -m rewind.windows.service start
```

The Windows Service implementation requires `pywin32`.

---

## Architecture

Rewind uses a modular architecture that separates collection, storage, analysis, and presentation.

| Component | Responsibility |
|---|---|
| Collectors | Collect system information |
| Snapshots | Capture historical system states |
| Database | Persist historical records using SQLite |
| Diff Engine | Detect differences between snapshots |
| Normalization | Standardize collected information |
| Significance | Evaluate the importance of changes |
| Correlation | Identify relationships between events |
| Timeline | Organize related events chronologically |
| Incidents | Support guided investigation |
| Reports | Generate and export investigation reports |
| Search | Search historical system records |
| Monitor | Coordinate scheduled background collection |
| CLI | Provide command-line access |
| UI | Provide the PySide6 desktop application |

### Project Structure

```text
rewind/
├── docs/                   # Technical documentation
├── migrations/             # Migration documentation
├── scripts/                # Build, benchmark and development tools
├── src/
│   └── rewind/
│       ├── actions/
│       ├── cli/
│       ├── collectors/
│       │   └── windows/
│       ├── config/
│       ├── core/
│       ├── correlation/
│       ├── database/
│       ├── diagnostics/
│       ├── diff/
│       ├── domain/
│       ├── history/
│       ├── incidents/
│       ├── monitor/
│       ├── normalization/
│       ├── reports/
│       ├── search/
│       ├── services/
│       ├── significance/
│       ├── simulation/
│       ├── snapshots/
│       ├── timeline/
│       ├── ui/
│       └── windows/
├── tests/
│   ├── fixtures/
│   ├── integration/
│   ├── simulation/
│   ├── ui/
│   ├── unit/
│   └── windows/
├── .gitignore
├── pyproject.toml
├── README.md
├── requirements.txt
└── requirements-dev.txt
```

---

## Development & Testing

Run the test suite using `unittest`:

```powershell
python -m unittest discover -s tests -t .
```

Alternatively, use pytest:

```powershell
pytest
```

For execution directly from the source tree:

```powershell
$env:PYTHONPATH = "src"
```

Windows-specific live collector tests are located in `tests/windows/`.

The test suite also includes unit, integration, simulation, and Qt-based UI regression tests.

### Building

Rewind includes a PyInstaller build script:

```powershell
scripts\build_exe.ps1
```

A complete Windows installer or MSIX package is not currently included.

---

## Privacy & Security

Rewind is designed around local data storage and minimal collection.

- System history is stored locally.
- No cloud account is required.
- No telemetry or activity tracking.
- File contents are not collected.
- Browsing history, keystrokes, screenshots, and clipboard contents are not accessed.
- Environment-variable values with potentially sensitive names, such as `TOKEN`, `KEY`, and `PASSWORD`, are excluded from storage.

Rewind is read-only by default. Optional startup management operations require explicit confirmation and support undo.

For more information:

- [Privacy](docs/privacy.md)
- [Security](docs/security.md)

---

## Design Considerations & Limitations

- **Correlation is not causation.** Rewind identifies relationships between events; it does not claim to establish definitive root causes.
- **Change timestamps:** Windows event information is used when available. Otherwise, timestamps represent when a change was first observed.
- **Hardware sensors:** Temperature readings depend on the availability of compatible sensor sources.
- **Registry monitoring:** Registry watchers provide additional snapshot triggers. Periodic reconciliation remains the primary source of truth.
- **Driver signatures:** Authenticode verification is not implemented. Driver signature information is populated using available WMI data.
- **Windows validation:** Collector behaviour and GUI rendering can vary across Windows configurations. Further real-world testing is important.
- **Database:** The current data layer uses Python's built-in `sqlite3` module and dataclasses. SQL operations are centralized in `database/repository.py`.

---

## Documentation

Detailed technical documentation is available in [`docs/`](docs/), including:

- Architecture and database design.
- Snapshot and diff engine implementation.
- Windows collectors.
- Event correlation and significance scoring.
- Privacy and security.
- Desktop UI architecture and design.
- Performance analysis and testing.

---

## License

No open-source license has been added yet. Until one is specified, the repository is subject to the copyright holder's applicable rights.

---

<p align="center">

**Rewind — Remember what changed. Understand what happened.**

</p>
