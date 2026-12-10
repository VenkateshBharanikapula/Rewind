# UI/UX audit (v0.4 → v0.5)

Method: read the design docs and every module under `src/rewind/ui/`, then audited with scripts (AST rules, palette contrast,
undefined names, hard-coded colours), your Windows audit report, and the backend benchmark.

## What worked (kept)
* The reference-derived Noir look and its component vocabulary (cards, ring gauges, status dots, accent pills).
* Single source of truth for navigation (`navmap.py`), a Qt-free palette module with contrast tests, paint-time colours (no stale styles).
* Backend services, CLI and the 129 original tests (all still pass; 161+ now).

## What did not work (fixed in v0.5)
| Area | Problem | Root cause | Resolution |
|---|---|---|---|
| Responsiveness | Lag when clicking, stuck controls | `Btn.sizeHint` ↔ `minimumSizeHint` recursion on every layout pass | Fixed + tests |
| Responsiveness | Freezes opening History/Timeline | 400 widget-cards built synchronously; per-label stylesheets; whole-page opacity effect | Virtualised lists; role-property colours; instant navigation |
| Responsiveness | Freezes on Snapshots, Settings, Investigate, startup toggle | Snapshot browse/compare, retention, vacuum, PDF export, registry write + snapshot ran on the GUI thread | `ui/aio.py` worker framework; AST-enforced |
| Stability | Cross-thread SQLite use possible | `check_same_thread=False`, one shared connection | Thread-confined connections + `clone()` |
| Visual consistency | Hover/press/loading behaved differently per screen | Ad-hoc inline styling and per-screen empty states | Design system + `ViewState` (loading/empty/error/content) everywhere |
| Information architecture | Security data collected but no screen; Diagnostics buried in Settings | Organic growth | Security and Diagnostics screens, hub entries, nav items |
| Data honesty | Every snapshot labelled "partial" on a standard account | Optional Event Log collector degraded snapshot status | Only required collectors decide status |
| Data honesty | Boot History silently empty | Windows denies the boot log to standard users | Explicit explanation + remedy on the screen |
| Code health | 286 Ruff findings (262 auto-fixable) | unused imports, stale `noqa` comments | `scripts/tidy_imports.py` run; curated Ruff config; static name test |

## Inconsistencies found and decided
* Two list technologies (widget lists vs tables) → one rule: **model/view for any list that can exceed ~50 rows**.
* Mixed use of toasts and modal dialogs → toasts for success/progress, modal dialogs only for confirmation and errors that need a decision.
* Settings stored but not applied (monitor intervals, Event Log toggle) → applied live (monitor reloads config; collectors list is dynamic).
