"""Guards for the theme system, the maximized-window layout fix, settings coverage and icons (all Qt-free)."""
import dataclasses
import pathlib
import re
import unittest

from rewind.config.settings import Settings
from rewind.ui import palettes as pal

UI = pathlib.Path(__file__).resolve().parents[2] / "src/rewind/ui"


def src(name: str) -> str:
    return (UI / name).read_text(encoding="utf-8")


class ThemeSystemTests(unittest.TestCase):
    def test_dark_and_light_define_exactly_the_same_keys_for_every_accent(self):
        base = pal.build(True).keys()
        for dark in (True, False):
            for accent in pal.ACCENTS:
                self.assertEqual(pal.build(dark, accent).keys(), base, f"{'dark' if dark else 'light'}/{accent}")

    def test_text_and_status_colours_are_readable_in_both_themes(self):
        pairs = [("text", "card_a", 7), ("text", "window", 7), ("text", "sidebar", 7), ("text2", "card_a", 5),
                 ("muted", "card_a", 4.5), ("muted", "window", 4.5), ("muted", "sidebar", 4.5),
                 ("green", "card_a", 3), ("red", "card_a", 3), ("amber", "card_a", 3), ("blue", "card_a", 3), ("purple", "card_a", 3)]
        for dark in (True, False):
            for accent in pal.ACCENTS:
                p = pal.build(dark, accent)
                for a, b, minimum in pairs:
                    with self.subTest(theme=p.name, accent=accent, fg=a, bg=b):
                        self.assertGreaterEqual(pal.contrast(getattr(p, a), getattr(p, b)), minimum)
                # accent as UI colour on cards, and text drawn on top of an accent fill (primary buttons)
                self.assertGreaterEqual(pal.contrast(p.accent, p.card_a), 3.0, f"{p.name}/{accent} accent on card")
                self.assertGreaterEqual(pal.contrast(p.on_accent, p.accent), 4.5, f"{p.name}/{accent} label on accent")

    def test_light_theme_is_not_an_inversion_of_dark(self):
        d, l = pal.build(True), pal.build(False)
        self.assertGreater(pal.luminance(l.window), pal.luminance(d.window))
        self.assertNotEqual(l.accent, d.accent)            # accents are re-tuned per theme for contrast
        self.assertNotEqual(l.green, d.green)              # so are status colours
        self.assertNotEqual(l.border, d.border)

    def test_no_hard_coded_colours_outside_the_theme_files(self):
        offenders = {}
        for f in UI.glob("*.py"):
            if f.name in ("palettes.py", "tokens.py"):
                continue
            hits = re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?=[\"'])|\brgba?\(\s*\d", f.read_text(encoding="utf-8"))
            hits = [h for h in hits if not h.startswith("rgba(") or True]
            # rgba(...) built from palette values uses f-string braces, not digits, so any literal digit form is a leak
            if hits:
                offenders[f.name] = hits
        self.assertEqual(offenders, {})

    def test_no_stale_palette_keys(self):
        keys = pal.build(True).keys()
        for f in UI.glob("*.py"):
            if f.name == "palettes.py":
                continue
            for m in re.finditer(r"\b(?:tk\.T|_t\(\))\.(\w+)", f.read_text(encoding="utf-8")):
                self.assertIn(m.group(1), keys | {"name"}, f"{f.name}: T.{m.group(1)} does not exist")


class MaximizedLayoutTests(unittest.TestCase):
    """Root cause of the 'compact when maximized' bug: a fixed outer margin + a framed, rounded inner window."""

    def test_window_fills_the_screen(self):
        app = src("app.py")
        self.assertNotIn("winframe", app)
        self.assertNotIn("u(34)", app)
        self.assertIn("setContentsMargins(0, 0, 0, 0)", app)              # root layout is flush
        self.assertIn("WindowStateChange", app)                           # padding adapts when maximized/restored
        self.assertIn("restoreGeometry", app)                             # size is remembered across launches
        self.assertIn("showMaximized", app)

    def test_scale_is_derived_from_the_screen_not_hard_coded(self):
        tokens = src("tokens.py")
        self.assertIn("def auto_scale", tokens)
        self.assertIn("screen_height()", src("app.py"))


class SettingsCoverageTests(unittest.TestCase):
    INTERNAL = {"theme", "palette", "log_level", "window_state", "window_geometry", "nav_open"}

    def test_every_user_facing_setting_has_a_control(self):
        ui = src("settings_ui.py") + src("screens.py") + src("app.py")
        for f in dataclasses.fields(Settings):
            if f.name in self.INTERNAL:
                continue
            with self.subTest(setting=f.name):
                self.assertIn(f.name, ui, f"{f.name} is stored but has no control")

    def test_settings_screen_has_feedback_and_live_wiring(self):
        s = src("settings_ui.py")
        self.assertIn('self.ctx["toast"]', s)
        for hook in ("set_theme_mode", "set_accent", "set_scale", "set_animations", "set_tooltips", "set_realtime", "test_notification"):
            self.assertIn(hook, s)
            self.assertIn(hook, src("app.py"))


class IconCoverageTests(unittest.TestCase):
    def test_every_navigation_entry_has_a_drawn_icon(self):
        from rewind.ui.navmap import SCREENS
        icons = src("icons.py")
        mapping = dict(re.findall(r'"([a-z]+)": "([a-z]+)"', icons[icons.index("NAV_ICON"):]))
        drawn = set(re.findall(r'name (?:==|in) \(?"([a-z]+)"', icons)) | set(re.findall(r'name in \("([a-z]+)", "([a-z]+)"\)', icons)[0] if re.findall(r'name in \("([a-z]+)", "([a-z]+)"\)', icons) else ())
        drawn |= {"cog", "gear"}
        for key in SCREENS:
            with self.subTest(screen=key):
                self.assertIn(key, mapping, "no icon assigned")
                self.assertIn(mapping[key], drawn, f"icon {mapping[key]!r} is never drawn")


if __name__ == "__main__":
    unittest.main()
