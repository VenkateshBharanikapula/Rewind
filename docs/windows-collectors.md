# Windows collectors

All collectors implement `Collector.collect(ctx) -> CollectionResult` (status, timestamp, duration, items, metrics,
events, warnings, errors, source, collector_version) and run under `collectors/runner.py` with a timeout, cancellation
flag, and exception isolation.

| Collector | Tier | Source | Entity types |
|---|---|---|---|
| os | full | registry (CurrentVersion, CPU key), psutil | os, hardware |
| applications | full | Uninstall keys (HKLM, WOW6432Node, HKCU) | application |
| services | full | Service Control Manager via psutil | service |
| startup | full | Run/RunOnce, StartupApproved, Startup folders | startup |
| drivers | full, heavy | WMI `Win32_PnPSignedDriver` via PowerShell | driver |
| scheduled_tasks | full, heavy | `Get-ScheduledTask` via PowerShell | scheduled_task |
| network | light | psutil + Tcpip/Network registry + Internet Settings | network_adapter, network_config |
| security | full | UAC, Defender policy, firewall profiles, RDP | security |
| environment | full | system + user environment (secrets redacted) | environment |
| storage | light | psutil | storage_volume (+ disk metrics) |
| system_metrics | light | psutil | metrics (CPU, memory, processes), boot event |
| event_log | full, heavy | `wevtutil` with curated queries | events, boot duration |

*Heavy* collectors are skipped by event-triggered snapshots. Volatile fields (running state, link speed, DHCP-lease
details) are deliberately not stored so they do not create noise.

Privileges: everything runs as a standard user. Some registry keys, Event Log channels and scheduled tasks may be
partially unreadable without elevation; Rewind records that as `partial`/`ACCESS_DENIED` rather than hiding it.
