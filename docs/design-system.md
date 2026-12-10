# Design system (v0.5)

**Principles:** calm dark-first surfaces; one accent for interaction, separate status colours for meaning; severity is always icon+text;
motion is short (140-340 ms) and purposeful; every data screen has loading, empty, error and content states.

| Token | Where | Notes |
|---|---|---|
| Palettes | `palettes.py` | Neo's Noir (dark), Daylight (light) + 5 accents; contrast-tested (text ≥ 7:1 on cards, muted ≥ 4.5:1, accent label ≥ 4.5:1) |
| Scale | `tokens.u()/fu()` | reference units × scale; auto from screen height, user override 85-130 % |
| Type | `tokens.font()` | Inter → Segoe UI Variable → Segoe UI; sizes 12-40 ref-px, weights 400-800 |
| Radius | 14 controls · 22-28 cards · pill for tabs/search | |
| Motion | `anim.py` | FAST 140 / NORMAL 220 / SLOW 340 ms, OutCubic; all off when Animations is disabled |

| Component | Module | States |
|---|---|---|
| `Btn` (primary / secondary / ghost / tab) | controls | hover, pressed, keyboard focus ring, disabled, busy spinner |
| `SearchField` | controls | hover, animated focus glow, clear, hint chip, suggestions, recents |
| `Toast` | controls | ok / info / warn / error, slide+fade |
| `Card`, `Panel`, `Chip`, `StatCard`, `Section` | kit, parts | hover border, cached background |
| `Gauge`, `ValueBar`, charts | kit | value animation (skipped when unchanged) |
| `ChangeList`, `DictTableModel` | lists | virtualised, hover/selected, keyboard navigation |
| `ViewState` | states | loading (skeleton after 150 ms), content, empty, error + retry |
| Nav (`NavItem`, `NavGroup`, `ThemeSwitch`) | shell | hover fade, active pill + bar, keyboard focus ring, badges, animated groups |

Accessibility: every nav item, toggle, card and list has an accessible name; full keyboard operation (Tab, arrows, Enter/Space,
Ctrl+K, F5, Alt+Left); contrast tests; severity never colour-only; Tooltip Mode explains every control in plain language.
