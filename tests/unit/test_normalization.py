import unittest

from rewind.normalization.normalizers import (
    extract_executable, is_secret_name, is_user_writable_path, looks_like_vpn, normalize_start_type,
    parse_install_date, split_list, version_tuple,
)


class NormalizationTests(unittest.TestCase):
    def test_extract_executable(self):
        self.assertEqual(extract_executable('"C:\\Program Files\\A B\\x.exe" -k run'), "C:\\Program Files\\A B\\x.exe")
        self.assertEqual(extract_executable("C:\\Windows\\system32\\svchost.exe -k netsvcs -p"), "C:\\Windows\\system32\\svchost.exe")
        self.assertEqual(extract_executable("\\??\\C:\\Windows\\drv.sys"), "C:\\Windows\\drv.sys")
        self.assertEqual(extract_executable(None), "")

    def test_user_writable(self):
        self.assertTrue(is_user_writable_path(r"C:\Users\bob\AppData\Local\Temp\x.exe"))
        self.assertFalse(is_user_writable_path(r"C:\Program Files\App\x.exe"))

    def test_install_date(self):
        self.assertEqual(parse_install_date("20260816"), "2026-08-16")
        self.assertIsNone(parse_install_date("garbage"))
        self.assertIsNone(parse_install_date("20261399"))

    def test_versions_and_misc(self):
        self.assertLess(version_tuple("140.0.7"), version_tuple("141.0"))
        self.assertEqual(normalize_start_type(2), "automatic")
        self.assertEqual(normalize_start_type("Demand"), "manual")
        self.assertTrue(is_secret_name("GITHUB_TOKEN"))
        self.assertFalse(is_secret_name("PATH"))
        self.assertTrue(looks_like_vpn("OpenVPN TAP-Windows Adapter"))
        self.assertEqual(split_list("1.1.1.1 8.8.8.8,9.9.9.9"), ["1.1.1.1", "8.8.8.8", "9.9.9.9"])


if __name__ == "__main__":
    unittest.main()
