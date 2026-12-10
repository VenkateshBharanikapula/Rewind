# Theme system and layout model (v0.4)

## Why the old theme switch looked broken (root causes found by audit)
* ~23 widgets set inline stylesheets (with literal hex colours) once, at construction; a theme change only re-styled a few of them.
* The "light" theme was a recolour of the dark layout; some surfaces were hard-coded dark.
* The accent colour was fused with the "ok/green" status colour, so it could not be themed.

## How it works now
* `ui/palettes.py` (Qt-free): two hand-designed base palettes (**Neo's Noir** dark, **Daylight** light) plus five accents
  (Emerald, Azure, Violet, Amber, Rose) with per-theme shades chosen for contrast. Status colours (ok/red/amber/blue/purple)
  are separate from the accent.
* `ui/tokens.py`: `T` = active palette; `set_theme(mode, accent)`; `set_scale()`; one global stylesheet built from tokens
  (menus, dialogs, calendar, sliders, tabs, combos, tables, scrollbars...).
* Components paint themselves from `T` at paint time (cards, buttons, nav, search, toggles, charts, chips); there are no
  inline colour stylesheets left. A test fails if a hex colour appears anywhere in `ui/` outside the two theme files.
* Changing theme, accent or interface size **rebuilds the whole UI** (with a cross-fade from a snapshot of the old one),
  so no widget can keep stale colours or sizes. Auto mode follows Windows and reacts when Windows switches.
* Tests: both themes define identical keys for every accent; WCAG contrast thresholds for text/muted/status/accent pairs;
  light is not an inversion; no hard-coded colours; no references to missing tokens.

## Window and layout (maximized-window fix)
Root cause: a fixed ~22 px outer margin around a rounded, bordered inner "frame" plus extra frame padding, always present and
not adapting to maximize. Now the central widget fills the window with no outer margin or frame; only a small design padding
remains (tighter when maximized, via `WindowStateChange`). Content areas stretch. Interface scale is chosen from the screen
height (override in Settings → Interface size). Window size and maximized state are remembered.

## Components (ui/controls.py, ui/icons.py, ui/anim.py)
`Btn` (primary / secondary / ghost / tab; animated hover, press, keyboard focus ring, busy spinner), `SearchField`
(animated focus glow, icon, clear, shortcut hint, live suggestions, recent searches, keyboard navigation), `Toast`
(transient confirmations), 30 vector icons, shared animation helpers honouring the Animations setting.
