# Testing

`python -m unittest discover -s tests -t .` (with `PYTHONPATH=src`) or `pytest`.

* `tests/unit` – normalization, diff + semantic text, significance, grouping, correlation.
* `tests/integration` – snapshot engine (failures, partial, timeouts, baselines, removal safety), collectors against an
  in-memory registry, migrations, retention, settings, scheduler, search, CLI.
* `tests/simulation` – every scenario, the demo story, investigation ranking, reports (incl. HTML escaping).
* `tests/windows` – live collectors; skipped automatically off Windows.

* v0.2 additions: `tests/integration/test_v2_features.py` (safe actions incl. undo and admin gating, autostart, boot/storage/health history, process correlation, doctor).

* v0.5: `tests/unit/test_gui_thread_rules.py` (performance rules, DB thread safety, query efficiency), `tests/unit/test_static_names.py`,
  `tests/ui/test_gui.py` (**real Qt, offscreen** - runs on your PC: widget init, button sizing, navigation, lazy screens, theme/accent
  switching, resize/maximize, background tasks, stale-result guard, error state, toasts, settings wiring, latency budgets).
  Run everything: `python -m unittest discover -s tests -t .` (the UI tests skip if PySide6 is missing).
