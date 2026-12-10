Migrations ship inside the package so they are installed with it: `src/rewind/database/migrations/NNN_name.sql`.
Each file runs in a transaction and must update `meta.schema_version`. Never edit a released migration; add a new one.
