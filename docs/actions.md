# Optional actions (explicit, confirmed, reversible)

Rewind is read-only by default. The only thing it can change - and only when you ask - is whether a **startup entry**
runs at sign-in. It uses the same switch as Task Manager's Startup tab (`...\Explorer\StartupApproved\...`), so nothing is
deleted and the program stays installed.

Flow: **plan** (shows the exact registry value and the state change, no write) → **you confirm** → **apply** (writes,
reads back to verify, records the previous value in the `actions` table) → a snapshot is taken so the change appears on
the timeline → **undo** restores the previous value (or removes the value if there was none).

* GUI: Startup page → select an entry → Disable…/Enable… → confirmation dialog; "Undo last action".
* CLI: `rewind startup --disable "Discord"` (asks to confirm; `--yes` skips), `rewind actions`, `rewind actions undo 3`.
* Machine-wide (HKLM) entries need administrator rights. Rewind never elevates itself; it tells you why it can't proceed.
* RunOnce entries are not toggleable (Windows removes them after they run).
* Not implemented, by design: uninstalling software, disabling services, editing drivers or any "cleaner/optimizer" behaviour.

Also optional: "Start monitor at sign-in" writes a per-user `HKCU\...\Run` value (`rewind autostart on|off`).
