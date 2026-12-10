import os
import tempfile
import unittest

from rewind.collectors.runner import run_collectors
from rewind.collectors.windows.applications import ApplicationsCollector
from rewind.collectors.windows.drivers import build_driver
from rewind.collectors.windows.environment import EnvironmentCollector
from rewind.collectors.windows.eventlog import normalize_event, parse_wevtutil_xml
from rewind.collectors.windows.network import NetworkCollector
from rewind.collectors.windows.os_hw import OsCollector
from rewind.collectors.windows.security import SecurityCollector
from rewind.collectors.windows.services import build_service
from rewind.collectors.windows.startup import StartupCollector, approved_state
from rewind.collectors.windows.tasks import build_task
from rewind.windows.registry import InMemoryRegistry, RegistryKeyNotFound, validate_registry_path

U = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"


class FakeRegistryCollectorTests(unittest.TestCase):
    def test_applications_collector_filters_and_normalizes(self):
        reg = InMemoryRegistry()
        reg.set("HKLM", f"{U}\\Chrome", DisplayName="Google Chrome", DisplayVersion="140.0", Publisher="Google LLC", InstallDate="20260312")
        reg.set("HKLM", f"{U}\\KB123", DisplayName="Security Update for X", ReleaseType="Security Update")
        reg.set("HKLM", f"{U}\\Sys", DisplayName="Hidden", SystemComponent=1)
        reg.set("HKLM", f"{U}\\NoName", Publisher="x")
        reg.set("HKCU", f"{U}\\Disc", DisplayName="Discord", DisplayVersion="1.0")
        r = run_collectors([ApplicationsCollector(reg)])[0]
        self.assertEqual(r.status, "ok")
        names = sorted(i.display_name for i in r.items)
        self.assertEqual(names, ["Discord", "Google Chrome"])
        chrome = next(i for i in r.items if i.display_name == "Google Chrome")
        self.assertEqual(chrome.attrs["install_date"], "2026-03-12")
        self.assertEqual((chrome.attrs["source"], chrome.attrs["confidence"]), ("registry", "high"))

    def test_applications_fail_cleanly_when_no_source_readable(self):
        r = run_collectors([ApplicationsCollector(InMemoryRegistry())])[0]
        self.assertEqual(r.status, "failed")
        self.assertEqual(r.errors[0].code, "NO_SOURCE")

    def test_startup_collector_registry_and_folder_and_disabled_state(self):
        reg = InMemoryRegistry()
        run = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
        reg.set("HKCU", run, Discord='"C:\\Discord\\Update.exe" --start', OneDrive="C:\\OD\\od.exe /background")
        reg.set("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", OneDrive=bytes([3, 0, 0]))
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "tool.lnk"), "w").close()
            open(os.path.join(d, "desktop.ini"), "w").close()
            r = run_collectors([StartupCollector(reg, folders=[("User Startup folder", d)])])[0]
        by = {i.display_name: i for i in r.items}
        self.assertEqual(set(by), {"Discord", "OneDrive", "tool"})
        self.assertEqual(by["OneDrive"].attrs["state"], "disabled")
        self.assertEqual(by["Discord"].attrs["executable"], "C:\\Discord\\Update.exe")

    def test_network_collector_reads_dns_gateway_and_proxy(self):
        reg = InMemoryRegistry()
        guid = "{AAAA-1}"
        base = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        cls = r"SYSTEM\CurrentControlSet\Control\Network\{4D36E972-E325-11CE-BFC1-08002BE10318}"
        reg.set("HKLM", f"{base}\\{guid}", EnableDHCP=1, NameServer="8.8.8.8,1.1.1.1", DhcpDefaultGateway=["192.168.1.1"])
        reg.set("HKLM", f"{cls}\\{guid}\\Connection", Name="Ethernet")
        reg.set("HKLM", f"{base}\\{{HIDDEN}}", EnableDHCP=1)
        reg.set("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Internet Settings", ProxyEnable=1, ProxyServer="proxy:8080")
        col = NetworkCollector(reg, adapters=[{"name": "Ethernet", "mac": "AA", "up": True}, {"name": "OpenVPN TAP", "mac": "BB", "up": False}])
        r = run_collectors([col])[0]
        by = {(i.entity_type, i.display_name): i for i in r.items}
        cfg = by[("network_config", "Ethernet configuration")].attrs
        self.assertEqual(cfg["dns_servers"], ["8.8.8.8", "1.1.1.1"])
        self.assertEqual(cfg["gateway"], ["192.168.1.1"])
        self.assertTrue(by[("network_config", "Proxy settings")].attrs["proxy_enabled"])
        self.assertTrue(by[("network_adapter", "OpenVPN TAP")].attrs["vpn_like"])
        self.assertEqual(sum(1 for t, _ in by if t == "network_config"), 2)  # hidden interface ignored

    def test_environment_secrets_are_redacted(self):
        reg = InMemoryRegistry()
        reg.set("HKCU", "Environment", Path="C:\\a", GITHUB_TOKEN="ghp_supersecret")
        r = run_collectors([EnvironmentCollector(reg)])[0]
        blob = str([i.attrs for i in r.items])
        self.assertNotIn("supersecret", blob)
        self.assertIn("<redacted>", blob)

    def test_os_and_security_collectors(self):
        reg = InMemoryRegistry()
        reg.set("HKLM", r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", ProductName="Windows 10 Pro", CurrentBuild="26100", UBR=4770, DisplayVersion="24H2")
        reg.set("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", EnableLUA=1)
        os_r = run_collectors([OsCollector(reg)])[0]
        self.assertEqual(os_r.items[0].attrs["product_name"], "Windows 11 Pro")  # build >= 22000
        sec = run_collectors([SecurityCollector(reg)])[0]
        uac = next(i for i in sec.items if i.natural_key == "uac")
        self.assertEqual(uac.attrs["value"], "on")
        self.assertEqual(next(i for i in sec.items if i.natural_key == "fw_public").attrs["value"], "not configured")

    def test_unavailable_collector_is_skipped_not_failed(self):
        from rewind.collectors.windows.drivers import DriversCollector
        import sys
        if sys.platform != "win32":
            self.assertEqual(run_collectors([DriversCollector()])[0].status, "skipped")


class ParserTests(unittest.TestCase):
    def test_build_service(self):
        s = build_service({"name": "Spooler", "display_name": "Print Spooler", "binpath": '"C:\\Windows\\System32\\spoolsv.exe"', "start_type": "automatic", "username": "LocalSystem"})
        self.assertEqual(s.attrs["executable"], "C:\\Windows\\System32\\spoolsv.exe")
        self.assertNotIn("status", s.attrs)  # volatile state is not stored

    def test_build_driver_and_task(self):
        d = build_driver({"DeviceName": "NVIDIA RTX", "DeviceID": "PCI\\X", "DriverVersion": "577.11", "DriverDate": "2026-08-01", "IsSigned": True})
        self.assertEqual(d.attrs["version"], "577.11")
        self.assertIsNone(build_driver({"DeviceName": None, "DeviceID": "x"}))
        t = build_task({"Path": "\\", "Name": "Scan", "Disabled": False, "Execute": "C:\\x\\scan.exe", "Triggers": "Logon;Daily"})
        self.assertEqual(t.attrs["triggers"], ["Daily", "Logon"])

    def test_startup_approved_flag(self):
        self.assertEqual(approved_state(bytes([2, 0])), "enabled")
        self.assertEqual(approved_state(bytes([3, 0])), "disabled")

    def test_registry_path_validation(self):
        with self.assertRaises(ValueError):
            validate_registry_path("HKLM", "SOFTWARE\\..\\SAM")
        with self.assertRaises(ValueError):
            validate_registry_path("HKCR", "x")
        with self.assertRaises(RegistryKeyNotFound):
            InMemoryRegistry().values("HKLM", "Nope")

    def test_event_log_xml_normalization(self):
        xml = """<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System>
        <Provider Name='Service Control Manager'/><EventID>7045</EventID><EventRecordID>9</EventRecordID>
        <TimeCreated SystemTime='2026-08-16T14:04:08.1234567Z'/></System>
        <EventData><Data Name='ServiceName'>XYZUpdater</Data><Data Name='ImagePath'>C:\\XYZ\\u.exe</Data></EventData></Event>
        <Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='Microsoft-Windows-Diagnostics-Performance'/>
        <EventID>100</EventID><TimeCreated SystemTime='2026-08-16T08:00:00.0Z'/></System><EventData><Data Name='BootTime'>41000</Data></EventData></Event>"""
        evs = parse_wevtutil_xml(xml)
        rec, metric = normalize_event(evs[0], "service_install")
        self.assertEqual((rec.subject, rec.event_id), ("XYZUpdater", 7045))
        rec2, metric2 = normalize_event(evs[1], "boot")
        self.assertEqual(metric2.value, 41.0)
        self.assertIn("41 s", rec2.summary)


if __name__ == "__main__":
    unittest.main()
