# Development

Add a collector: subclass `Collector`, set `name`, `tier`, `entity_types`, return `Item`s with a stable `natural_key`
and only non-volatile attributes, add semantic text in `diff/semantic.py`, a rule in `significance/engine.py`, register
it in `collectors/windows/__init__.py`, and test it against `InMemoryRegistry`.
Add a scenario: edit `simulation/scenarios.py`. Phases of the original plan map to packages 1:1.
