# Database

SQLite in WAL mode, UTC ISO-8601 timestamps. Location: `%LOCALAPPDATA%\Rewind\rewind.db` (`REWIND_HOME` overrides).

Tables: `meta`, `snapshots`, `collector_results`, `entities`, `entity_versions`, `snapshot_members`, `changes`,
`events`, `system_metrics`, `system_metrics_hourly`, `investigations`, `investigation_findings`, `reports`.

* `entities(type, natural_key)` is identity; `entity_versions(valid_from, valid_to, content_hash, payload)` is history.
* State at time *T*: `valid_from <= T AND (valid_to IS NULL OR valid_to > T)`.
* `changes` stores the semantic sentence, severity, score and *why* at detection time (with `analysis_version`).
* Migrations: `src/rewind/database/migrations/NNN_name.sql`; the schema version is in `meta`. Upgrades make a
  `.bak-vN` copy first and never delete history. A database from a newer Rewind is refused.
* Retention (defaults, configurable): detailed snapshots 60 days, aggregated state/events 1 year, HIGH+ changes 5 years.
  Metrics older than the detail window are rolled up to hourly averages. `rewind database info|retention|vacuum`.
