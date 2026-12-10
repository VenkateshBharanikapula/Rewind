import unittest

from rewind.core.constants import Severity
from rewind.diff.engine import compute_changes
from rewind.domain.models import StateEntry
from rewind.significance.engine import assess, level_for


def one(before, after):
    return assess(compute_changes(before, after)[0])


class SignificanceTests(unittest.TestCase):
    def test_application_update_is_low(self):
        c = one({("application", "a"): StateEntry("Chrome", {"version": "1"})}, {("application", "a"): StateEntry("Chrome", {"version": "2"})})
        self.assertEqual(c.severity, Severity.LOW)

    def test_new_startup_entry_is_medium(self):
        c = one({}, {("startup", "s"): StateEntry("X", {"name": "X", "executable": r"C:\Program Files\X\x.exe"})})
        self.assertEqual(c.severity, Severity.MEDIUM)

    def test_new_autostart_service_is_high_and_explained(self):
        c = one({}, {("service", "s"): StateEntry("Svc", {"start_type": "automatic", "executable": r"C:\Program Files\X\s.exe"})})
        self.assertGreaterEqual(c.severity, Severity.HIGH)
        self.assertIn("start automatically", c.why)
        self.assertTrue(c.factors)

    def test_unsigned_user_writable_service_is_critical(self):
        c = one({}, {("service", "s"): StateEntry("Svc", {"start_type": "automatic", "signed": False,
                                                         "executable": r"C:\Users\a\AppData\Roaming\s.exe", "run_as": "LocalSystem"})})
        self.assertEqual(c.severity, Severity.CRITICAL)

    def test_dns_change_is_high(self):
        c = one({("network_config", "n"): StateEntry("E", {"interface": "E", "dns_servers": ["192.168.1.1"]})},
                {("network_config", "n"): StateEntry("E", {"interface": "E", "dns_servers": ["8.8.8.8"]})})
        self.assertEqual(c.severity, Severity.HIGH)

    def test_builtin_task_is_info(self):
        c = one({}, {("scheduled_task", "t"): StateEntry("Foo", {"path": "\\Microsoft\\Windows\\Foo\\"})})
        self.assertEqual(c.severity, Severity.INFO)

    def test_every_change_has_a_reason(self):
        c = one({}, {("environment", "e"): StateEntry("FOO", {"name": "FOO"})})
        self.assertTrue(c.why)

    def test_thresholds(self):
        self.assertEqual(level_for(0), Severity.INFO)
        self.assertEqual(level_for(25), Severity.MEDIUM)
        self.assertEqual(level_for(100), Severity.CRITICAL)


if __name__ == "__main__":
    unittest.main()
