# UI architecture (v0.5)

```
Windows ─► collectors ─► SnapshotEngine ─► SQLite ◄── Repository ◄── RewindService (facade) ◄── CLI
                                                                         ▲
                                       clone() = own connection per thread │
GUI thread ── MainWindow ── lazy Screen factories ── Screen.load(fetch, render) ──► ui/aio (QThreadPool, 3 workers)
   ▲                 │                                                              │ fetch(svc) runs here
   └── results via queued slot (always on GUI thread) ◄────────────────────────────┘
HardwareSampler (own thread, demand-driven, paused when hidden) ─► live gauges (GUI polls cached values)
Monitor process (separate) ─► same database (WAL), reloads settings from config.toml
```

## Layers and rules
1. **`ui/palettes.py`, `navmap.py`, `helptext.py` are Qt-free** (unit-tested anywhere).
2. **`tokens.py`** - scale, fonts, active palette `T`, one global stylesheet. Colours are read at paint time.
3. **`kit.py`, `controls.py`, `parts.py`, `icons.py`, `anim.py`, `lists.py`, `states.py`** - the component library (see design-system.md).
4. **Screens** subclass `Screen`: `refresh()` starts a load and returns immediately; `update_live()` only copies already-sampled numbers;
   `needs` declares sensors; `restyle()` is a no-op because theme changes rebuild.
5. **`aio.py`** - the only threading mechanism. `run_query(fetch, ok, err)`; per-thread service clones; queued delivery; screens guard with `_gen`.
6. **`app.py`** - window, lazy screen registry, theme/accent/scale rebuild with cross-fade, tray, notifications, geometry persistence.
7. The UI never imports Windows collectors; it talks to `RewindService` only.

## Enforced by tests (tests/unit/test_gui_thread_rules.py, test_static_names.py, tests/ui/test_gui.py)
* no `minimumSizeHint()` inside `sizeHint()`; no `setStyleSheet` in `Text`; no whole-page opacity effects; card art cached
* `refresh()`/`update_live()` never call `self.svc.*` directly; heavy service calls only inside worker closures
* connections are thread-confined; `clone()` works; stale results dropped; errors reach the error state
* screens built lazily; every screen opens in dark and light; theme/accent switches rebuild and keep the page; resize/maximize layout
* navigation latency budgets; 20 000-row list; no undefined names

## Resource cleanup
Worker bridges are tracked and `deleteLater()`'d after delivery; ViewState/Skeleton timers stop when hidden; `Btn` spinners stop when
not busy; the old central widget is `deleteLater()`'d on rebuild; the sampler thread stops on quit; `Card` pixmap cache is bounded (96).
