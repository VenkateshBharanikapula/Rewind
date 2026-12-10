BEGIN;

-- Every system-changing action Rewind performs on request (always explicit, confirmed, and reversible).
CREATE TABLE actions (
    id           INTEGER PRIMARY KEY,
    created_at   TEXT NOT NULL,
    kind         TEXT NOT NULL,             -- disable_startup | enable_startup
    entity_type  TEXT NOT NULL,
    entity_key   TEXT NOT NULL,
    display_name TEXT NOT NULL,
    hive         TEXT NOT NULL,
    reg_path     TEXT NOT NULL,
    value_name   TEXT NOT NULL,
    previous     TEXT,                      -- hex of the previous value, NULL if the value did not exist
    applied      TEXT,                      -- hex of the value written
    status       TEXT NOT NULL,             -- applied | failed | undone
    detail       TEXT,
    undone_at    TEXT
);
CREATE INDEX idx_actions_created ON actions(created_at);

INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', '2');
COMMIT;
