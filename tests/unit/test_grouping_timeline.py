import unittest
from datetime import timedelta

from rewind.core.constants import Severity
from rewind.domain.models import Change
from rewind.timeline.grouping import ActivityGroup, group_changes, tokens
from tests.helpers import T0


def ch(etype, ctype, display, minutes, **attrs):
    name = display
    return Change(etype, name, name, ctype, after=attrs, occurred_at=T0 + timedelta(minutes=minutes),
                  semantic_text=f"{ctype} {name}", severity=Severity.MEDIUM, id=int(minutes * 10) + len(name))


class GroupingTests(unittest.TestCase):
    def test_related_changes_fold_into_one_installation(self):
        items = [ch("application", "added", "XYZ Cleaner", 0, name="XYZ Cleaner"),
                 ch("service", "added", "XYZUpdater", 1, executable=r"C:\Program Files\XYZ\updater.exe"),
                 ch("startup", "added", "XYZ Cleaner", 1.2, executable=r"C:\Program Files\XYZ\x.exe"),
                 ch("scheduled_task", "added", "XYZ Scan", 2)]
        out = group_changes(items)
        self.assertEqual(len(out), 1)
        g = out[0]
        self.assertIsInstance(g, ActivityGroup)
        self.assertEqual(g.title, "Application installation")
        self.assertEqual(len(g.changes), 4)

    def test_unrelated_changes_stay_separate(self):
        out = group_changes([ch("application", "added", "Alpha Tool", 0, name="Alpha Tool"),
                             ch("driver", "modified", "Bravo Graphics", 1, device="Bravo Graphics")])
        self.assertEqual(len(out), 2)

    def test_related_but_far_apart_in_time_are_not_grouped(self):
        out = group_changes([ch("application", "added", "XYZ Cleaner", 0), ch("service", "added", "XYZUpdater", 90)])
        self.assertEqual(len(out), 2)

    def test_tokens_split_camel_case_and_drop_stopwords(self):
        t = tokens(ch("service", "added", "XYZUpdater", 0))
        self.assertIn("xyz", t)
        self.assertNotIn("updater", t)


if __name__ == "__main__":
    unittest.main()
