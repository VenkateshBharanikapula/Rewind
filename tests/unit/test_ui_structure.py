"""Qt-free checks that keep the navigation honest: every visible option has a screen, a title, help text and a way back."""
import unittest

from rewind.ui.helptext import BUTTON_HELP, GLOSSARY, NAV_HELP, match_glossary
from rewind.ui.navmap import BACK, GROUPS, HUB_ITEMS, NAV_TITLES, SCREENS, SIDEBAR


class NavigationStructureTests(unittest.TestCase):
    def visible_keys(self):
        keys = []
        for _sect, items in SIDEBAR:
            for k in items:
                keys.append(k)
                keys += [c for c, _ in GROUPS.get(k, ("", []))[1]]
        return keys

    def test_every_sidebar_option_has_a_screen_title_and_help(self):
        for k in self.visible_keys():
            with self.subTest(k):
                self.assertIn(k, SCREENS, "visible nav option without a registered screen")
                self.assertIn(k, NAV_TITLES)
                self.assertIn(k, NAV_HELP, "Tooltip Mode has nothing to say about this option")

    def test_every_screen_is_reachable_from_the_ui(self):
        reachable = set(self.visible_keys()) | {"search"} | {k for k, _, _ in HUB_ITEMS}
        for s in SCREENS:
            self.assertIn(s, reachable, f"{s} is registered but cannot be reached")

    def test_hub_covers_every_history_tool(self):
        hub = {k for k, _, _ in HUB_ITEMS}
        for k in ("whatchanged", "timeline", "investigate", "health", "boot", "software", "services", "startup",
                  "drivers", "netconfig", "snapshots", "reports"):
            self.assertIn(k, hub)
        for k in hub:
            self.assertIn(k, SCREENS)

    def test_sub_screens_have_a_valid_back_target(self):
        for k, target in BACK.items():
            self.assertIn(k, SCREENS)
            self.assertIn(target, SCREENS)

    def test_no_screen_is_titled_beta(self):
        self.assertFalse(any("beta" in t.lower() for t in NAV_TITLES.values()))


class HelpTextTests(unittest.TestCase):
    def test_glossary_matching(self):
        self.assertEqual(match_glossary("Utilization")[0], "Utilization")
        self.assertEqual(match_glossary("Clock Speed")[0], "Clock speed")
        self.assertIsNotNone(match_glossary("Boot duration"))
        self.assertIsNone(match_glossary("Rewind found no medium or higher significance changes and this sentence is long and unrelated used"))
        self.assertIsNone(match_glossary(""))

    def test_help_entries_are_plain_sentences(self):
        for k, (title, text) in {**NAV_HELP, **GLOSSARY}.items():
            self.assertTrue(title and len(text) > 20, k)
        for k, text in BUTTON_HELP.items():
            self.assertGreater(len(text), 20, k)


if __name__ == "__main__":
    unittest.main()


class AppRegistrationTests(unittest.TestCase):
    def test_app_registers_exactly_the_screens_in_the_nav_map(self):
        import pathlib
        import re

        src = (pathlib.Path(__file__).resolve().parents[2] / "src/rewind/ui/app.py").read_text(encoding="utf-8")
        registered = set(re.findall(r'^\s+"([a-z]+)": lambda: ', src, re.M))
        self.assertEqual(registered, set(SCREENS))
