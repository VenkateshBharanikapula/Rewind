# Snapshot engine

1. Choose collectors by kind: `light` (tier=light), `event` (non-heavy), `full` (all).
2. Run them in parallel with per-collector timeouts.
3. In one transaction: create snapshot → store each collector result → (if baseline already established) diff the
   result against current state → persist versions → score changes → refine times from Event Log → store metrics/events.
4. Status: `complete`, `partial` (any collector failed/partial), `failed` (nothing usable).

Schedule (`monitor/worker.py`): light every 10 min, full every 45 min (configurable), event-triggered snapshots
(debounced 15 s after a registry notification), a full snapshot after a sleep/resume gap, daily retention.
