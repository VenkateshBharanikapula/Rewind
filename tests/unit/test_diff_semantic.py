import unittest

from rewind.diff.engine import compute_changes
from rewind.domain.models import StateEntry


def S(display, **attrs):
    return StateEntry(display, attrs)


class DiffTests(unittest.TestCase):
    def test_added_removed_modified_unchanged(self):
        before = {("application", "a"): S("Chrome", version="140"), ("application", "b"): S("ABC Tool", version="5.0"),
                  ("application", "c"): S("Same", version="1")}
        after = {("application", "a"): S("Chrome", version="141"), ("application", "c"): S("Same", version="1"),
                 ("application", "d"): S("XYZ Cleaner", version="2.1", publisher="XYZ")}
        ch = {c.display_name: c for c in compute_changes(before, after)}
        self.assertEqual(set(ch), {"Chrome", "ABC Tool", "XYZ Cleaner"})  # "Same" is UNCHANGED
        self.assertEqual(ch["Chrome"].change_type, "modified")
        self.assertEqual(ch["ABC Tool"].change_type, "removed")
        self.assertEqual(ch["XYZ Cleaner"].change_type, "added")

    def test_semantic_sentences(self):
        before = {("application", "a"): S("Google Chrome", version="140.0"),
                  ("service", "s"): S("XYZUpdater", start_type="manual"),
                  ("driver", "d"): S("NVIDIA GeForce", version="576.52"),
                  ("network_config", "n"): S("Ethernet configuration", interface="Ethernet", dns_servers=["192.168.1.1"])}
        after = {("application", "a"): S("Google Chrome", version="141.0"),
                 ("service", "s"): S("XYZUpdater", start_type="automatic"),
                 ("driver", "d"): S("NVIDIA GeForce", version="577.11"),
                 ("network_config", "n"): S("Ethernet configuration", interface="Ethernet", dns_servers=["8.8.8.8"])}
        text = {c.entity_type: c.semantic_text for c in compute_changes(before, after)}
        self.assertEqual(text["application"], "Google Chrome updated from version 140.0 to version 141.0.")
        self.assertEqual(text["service"], "XYZUpdater changed from manual startup to automatic startup.")
        self.assertIn("576.52 to 577.11", text["driver"])
        self.assertEqual(text["network_config"], "DNS servers on Ethernet changed from 192.168.1.1 to 8.8.8.8.")
        for t in text.values():  # never raw field dumps
            self.assertNotIn("!=", t)

    def test_downgrade_is_reported_as_downgrade(self):
        c = compute_changes({("application", "a"): S("X", version="2.0")}, {("application", "a"): S("X", version="1.0")})[0]
        self.assertIn("downgraded", c.semantic_text)

    def test_removals_limited_to_observed_types(self):
        before = {("service", "s"): S("Svc", start_type="manual"), ("application", "a"): S("App", version="1")}
        after = {}
        got = compute_changes(before, after, removals_for=["application"])
        self.assertEqual([c.entity_type for c in got], ["application"])  # service collector failed => unknown, not removed

    def test_ignored_fields_do_not_create_changes(self):
        b = {("application", "a"): S("X", version="1", install_location="C:\\a")}
        a = {("application", "a"): S("X", version="1", install_location="D:\\a")}
        self.assertEqual(compute_changes(b, a), [])

    def test_path_variable_change_lists_added_entries(self):
        b = {("environment", "e"): S("Path (user)", name="Path", scope="user", value="C:\\a;C:\\b")}
        a = {("environment", "e"): S("Path (user)", name="Path", scope="user", value="C:\\a;C:\\b;C:\\evil")}
        self.assertIn("added C:\\evil", compute_changes(b, a)[0].semantic_text)


if __name__ == "__main__":
    unittest.main()
