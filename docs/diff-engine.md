# Diff engine

`diff.compute_changes(before, after, removals_for)` aligns items by `(entity_type, natural_key)` and reports
ADDED / REMOVED / MODIFIED (unchanged items are simply absent). Per-type ignored fields avoid noise.
`diff/semantic.py` renders each change as a sentence; nothing user-facing is a raw field dump.
`removals_for` restricts REMOVED to types that were fully observed, so a failed collector can never look like a removal.
