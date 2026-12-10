# Troubleshooting

* **Snapshot shows `partial`**: `rewind snapshot show <id>` lists each collector's status and error code
  (e.g. `ACCESS_DENIED`). Run elevated once to confirm; partial data is still stored and safe.
* **Monitor “not running”**: start `rewind monitor` or the scheduled task; only one monitor can run (lock file).
* **No changes yet**: the first snapshot is a baseline. Make a change, then run `rewind snapshot`.
* **Drivers/tasks collector slow or timing out**: they use PowerShell; check execution is not blocked by policy.
* **PDF export fails**: needs PySide6; HTML/JSON/CSV always work.
* **Logs**: `%LOCALAPPDATA%\Rewind\logs\rewind.log`. Database: `rewind database info`.
