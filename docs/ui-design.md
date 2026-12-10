# UI design notes

The desktop UI follows the five reference screens (Home, Performance Analysis, My Processor, My PC / My RAM, Optimize).

**Measured from the references** (2576×1932 renders): window `#151515` on page `#090a0c`, sidebar `#110d0e`,
cards `#161317 → #0f0d10`, accent green `#10d09b`, alert red `#d64126`, track `#363639`, bar fill `#e2e3e4`,
gauge blue `#67c8f8`, chart purple `#c78cff`. Reference geometry: window 2088×1172 (scale 0.64 in `ui/tokens.py`),
sidebar 275 wide, Home grid columns 520 : 538 : 295 : 297 and rows 230 : 235 : 225 : 215.
Everything is declared in reference units and scaled with `u()`; palettes are `NOIR` (default, "Neo's Noir") and `DAYLIGHT`.

**Components** (`ui/kit.py`): gradient cards with hairline borders, 270° ring gauge with end knob, status dots with glow,
thin utilization bars, animated toggles, area/line/bar/pie charts, chips, arrow buttons. Gauges, bars, toggles, card hover
and page changes animate.

**Mapping of reference features to Rewind** (so nothing in the UI is fake):

| Reference | Rewind |
|---|---|
| IQON logo, avatar photo, e-mail | Rewind logo; initial avatar; Windows user name and PC name |
| Processor / Video Card / RAM / Storage / Network tiles, My PC, My Processor/RAM pages | Real live data from `services/hardware.py` (psutil; GPU via `nvidia-smi` when present) |
| Temperature gauge | Real temperature only when available (NVIDIA GPU). Windows exposes no CPU temperature without a vendor driver, so the CPU gauge shows load instead; it never invents a number |
| Performance Analyzer / Optimization / Health Center / 24/7 Support cards | Change Analyzer / Investigation / Snapshot Center / Reports (Rewind's real features) |
| "Optimize", "Debloat", subscription page, "Talk to a professional" | Not built: they change the system, need a paywall/support backend, or contradict Rewind's read-only design |
| Performance Analysis (FPS capture) | Investigations screen: saved investigations list, metric chart with change markers, ranked-score bars, correlation breakdown |
| Tooltip Mode | Real: on = hover explains tiles in plain words; off = tooltips silent |
| Platform Settings toggles | Bound to real settings (notifications, event-triggered snapshots, default page, live monitoring, performance logs) |

**Not reproducible from screenshots:** the dotted/wireframe artwork (drawn procedurally instead), the exact typeface
(Inter if installed, otherwise Segoe UI), and the avatar photo. Pixel parity needs side-by-side comparison on a real display.

## v0.2 screens
What Changed (severity stat cards + ranked change cards with per-item Investigate), Timeline (day-grouped cards + detail
drawer with WHY and nearby changes), Health History, Boot History, Startup (enable/disable with confirmation and an action
log), Home call-to-action (first snapshot / start monitoring). Cards use a left severity bar plus an icon and text label,
so severity is never colour-only.

## v0.3 navigation and History overhaul
**Navigation** (`ui/navmap.py` is the single source of truth, covered by `tests/unit/test_ui_structure.py`): Home · MAIN › My PC ·
CHANGES › What Changed, Timeline, Investigate · ARCHIVE › History (hub), Reports · APP › Settings. Groups ("My PC", "History") open their
own page *and* expand; the chevron only expands. The list scrolls, so every option stays reachable at any window height. Items are
keyboard-focusable (Tab, arrows, Enter/Space, Left/Right to collapse/expand), show a focus ring, carry accessible names, and
What Changed shows a badge with unreviewed important changes. Shortcuts: Ctrl+K search, F5 refresh, Alt+Left back. Header search opens
a results screen (changes, apps, services, events, dates). The "beta" tag was removed.

**Tooltip Mode** (`ui/tooltips.py`, text in `ui/helptext.py`): the earlier version waited for Qt tooltip events that child widgets don't
receive and most tiles had no text. It now listens for Enter/Leave, shows its own explanation bubble, and resolves text from an explicit
`explain` property, the widget type (gauges, bars, chips, nav items, buttons) or a glossary of visible labels. Switching it on shows a
confirmation bubble and the header says ON/Off.

**History hub**: one card per tool with a live number. **What Changed**: severity stat cards (click to filter), category chips,
NEEDS ATTENTION / WORTH A LOOK / MINOR sections, expandable cards with WHY, "Mark all as reviewed", "Copy summary".
**Timeline**: range + severity segments (incl. custom dates), category chips, debounced search, activity strip (click to jump),
expandable cards, expand/collapse all. **Investigate**: problem choice cards, quick time chips, look-back slider, suspect cards with score
rings and expandable reasons, chart/before-after/behaviour tabs, export, delete. **Software / Services / Startup / Drivers / Network**:
master-detail browsers with search, filters, CSV export, version/change history and nearby changes. **Snapshots**: overview with collector
status, browse contents, compare any two. **Reports**: open, show in folder, remove.

## v0.4 navigation, search, settings
Navigation is a flat list (no tree lines, no outlines): every entry has its own vector icon; the active item gets a soft accent
gradient pill plus a short accent bar; hover fades in; groups (My PC, History) expand with an animated height change and a rotating
chevron; focus rings appear only for keyboard focus. A Dark / Light / Auto switch with a sliding pill sits at the bottom of the sidebar.
Search is a pill field with live suggestions. Settings is organised into Appearance, Monitoring, Notifications, Data & storage,
System and About; every control applies immediately, is persisted, is read by the engine and confirms with a toast. See `docs/theming.md`.
