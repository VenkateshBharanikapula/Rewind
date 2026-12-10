BEGIN;

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE snapshots (
    id               INTEGER PRIMARY KEY,
    kind             TEXT NOT NULL,            -- light | full | event
    trigger          TEXT NOT NULL DEFAULT 'scheduled',
    started_at       TEXT NOT NULL,
    finished_at      TEXT,
    duration_ms      INTEGER,
    status           TEXT NOT NULL,            -- running | complete | partial | failed
    schema_version   INTEGER NOT NULL,
    analysis_version INTEGER NOT NULL,
    system_id        TEXT,
    summary          TEXT                      -- JSON: entity counts per type
);
CREATE INDEX idx_snapshots_started ON snapshots(started_at);

CREATE TABLE collector_results (
    id           INTEGER PRIMARY KEY,
    snapshot_id  INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    collector    TEXT NOT NULL,
    version      TEXT NOT NULL,
    status       TEXT NOT NULL,                -- ok | partial | failed | skipped
    duration_ms  INTEGER NOT NULL,
    item_count   INTEGER NOT NULL DEFAULT 0,
    source       TEXT,
    warnings     TEXT,
    errors       TEXT
);
CREATE INDEX idx_cr_snapshot ON collector_results(snapshot_id);
CREATE INDEX idx_cr_collector ON collector_results(collector, status);

-- Stable identity of a thing (an application, a service, ...)
CREATE TABLE entities (
    id           INTEGER PRIMARY KEY,
    entity_type  TEXT NOT NULL,
    natural_key  TEXT NOT NULL,
    display_name TEXT NOT NULL,
    first_seen   TEXT NOT NULL,
    last_seen    TEXT NOT NULL,
    removed_at   TEXT,
    UNIQUE(entity_type, natural_key)
);
CREATE INDEX idx_entities_type ON entities(entity_type, removed_at);
CREATE INDEX idx_entities_name ON entities(display_name);

-- Immutable versions; only a changed entity creates a new row.
CREATE TABLE entity_versions (
    id                INTEGER PRIMARY KEY,
    entity_id         INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    content_hash      TEXT NOT NULL,
    payload           TEXT NOT NULL,           -- JSON attributes
    valid_from        TEXT NOT NULL,
    valid_to          TEXT,
    first_snapshot_id INTEGER
);
CREATE INDEX idx_versions_entity ON entity_versions(entity_id, valid_from);
CREATE INDEX idx_versions_valid ON entity_versions(valid_from, valid_to);

CREATE TABLE snapshot_members (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    version_id  INTEGER NOT NULL REFERENCES entity_versions(id) ON DELETE CASCADE,
    PRIMARY KEY (snapshot_id, version_id)
);

CREATE TABLE changes (
    id               INTEGER PRIMARY KEY,
    snapshot_id      INTEGER REFERENCES snapshots(id) ON DELETE SET NULL,
    prev_snapshot_id INTEGER,
    entity_id        INTEGER,
    entity_type      TEXT NOT NULL,
    entity_key       TEXT NOT NULL,
    display_name     TEXT NOT NULL,
    change_type      TEXT NOT NULL,
    occurred_at      TEXT NOT NULL,
    detected_at      TEXT NOT NULL,
    semantic_text    TEXT NOT NULL,
    severity         INTEGER NOT NULL,
    score            INTEGER NOT NULL,
    why              TEXT NOT NULL,
    details          TEXT,                     -- JSON: field_changes, factors, after
    analysis_version INTEGER NOT NULL
);
CREATE INDEX idx_changes_time ON changes(occurred_at);
CREATE INDEX idx_changes_type ON changes(entity_type, entity_key);
CREATE INDEX idx_changes_sev ON changes(severity, occurred_at);
CREATE INDEX idx_changes_snapshot ON changes(snapshot_id);

CREATE TABLE events (
    id       INTEGER PRIMARY KEY,
    ts       TEXT NOT NULL,
    source   TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    subject  TEXT NOT NULL DEFAULT '',
    summary  TEXT NOT NULL,
    raw_ref  TEXT,
    UNIQUE(source, event_id, ts, subject)
);
CREATE INDEX idx_events_ts ON events(ts);
CREATE INDEX idx_events_cat ON events(category, ts);

CREATE TABLE system_metrics (
    id    INTEGER PRIMARY KEY,
    ts    TEXT NOT NULL,
    name  TEXT NOT NULL,
    value REAL NOT NULL
);
CREATE INDEX idx_metrics_name_ts ON system_metrics(name, ts);

CREATE TABLE system_metrics_hourly (
    hour  TEXT NOT NULL,
    name  TEXT NOT NULL,
    value REAL NOT NULL,
    n     INTEGER NOT NULL,
    PRIMARY KEY (hour, name)
);

CREATE TABLE investigations (
    id           INTEGER PRIMARY KEY,
    created_at   TEXT NOT NULL,
    problem      TEXT NOT NULL,
    problem_time TEXT NOT NULL,
    lookback_min INTEGER NOT NULL,
    before_ts    TEXT NOT NULL,
    after_ts     TEXT NOT NULL,
    summary      TEXT,
    analysis_version INTEGER NOT NULL
);

CREATE TABLE investigation_findings (
    id               INTEGER PRIMARY KEY,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    change_id        INTEGER,
    title            TEXT NOT NULL,
    occurred_at      TEXT NOT NULL,
    score            INTEGER NOT NULL,
    classification   TEXT NOT NULL,
    reasons          TEXT NOT NULL,            -- JSON list
    group_title      TEXT
);
CREATE INDEX idx_findings_inv ON investigation_findings(investigation_id);

CREATE TABLE reports (
    id               INTEGER PRIMARY KEY,
    created_at       TEXT NOT NULL,
    investigation_id INTEGER REFERENCES investigations(id) ON DELETE SET NULL,
    format           TEXT NOT NULL,
    path             TEXT NOT NULL
);

INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', '1');
COMMIT;
