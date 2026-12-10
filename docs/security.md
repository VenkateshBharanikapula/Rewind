# Security model

Read-only by default; standard-user process; no `shell=True`; subprocesses use fixed absolute executables, constant
scripts and hard timeouts (`windows/powershell.py`, `eventlog.py`); registry hives are allow-listed and paths validated
(`windows/registry.py`); HTML reports escape all values; SQL is parameterised (LIKE wildcards escaped); no arbitrary
command execution anywhere. Optional future actions (disable startup entry etc.) must be explicit, confirmed, and
record previous state first; none are implemented. Administrator rights are never required to run the GUI.
