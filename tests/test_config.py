"""Tests for CLI parsing and configuration validation."""

import unittest

from nettool.cli import main, parse_config
from nettool.config import ModuleName, OperationMode


class TestConfigAndCli(unittest.TestCase):
    def test_defaults(self) -> None:
        cfg = parse_config([])
        self.assertEqual(cfg.mode, OperationMode.SILENT)
        self.assertEqual(
            cfg.modules,
            (ModuleName.ARP, ModuleName.DNS, ModuleName.HTTP_PROXY),
        )
        self.assertEqual(cfg.proxy_port, 8080)
        self.assertEqual(cfg.interval_sec, 2.0)
        self.assertFalse(cfg.dry_run)

    def test_parse_custom_flags(self) -> None:
        cfg = parse_config(
            [
                "--interface",
                "eth0",
                "--mode",
                "aggressive",
                "--modules",
                "arp,dns",
                "--targets",
                "10.10.0.10,10.10.0.11",
                "--domain",
                "bank.lab=10.10.0.66",
                "--domain",
                "shop.lab=10.10.0.66",
                "--proxy-port",
                "8443",
                "--interval",
                "1.5",
                "--dry-run",
            ]
        )
        self.assertEqual(cfg.interface, "eth0")
        self.assertEqual(cfg.mode, OperationMode.AGGRESSIVE)
        self.assertEqual(cfg.modules, (ModuleName.ARP, ModuleName.DNS))
        self.assertEqual(cfg.targets, ("10.10.0.10", "10.10.0.11"))
        self.assertEqual(
            cfg.domains,
            {"bank.lab": "10.10.0.66", "shop.lab": "10.10.0.66"},
        )
        self.assertEqual(cfg.proxy_port, 8443)
        self.assertEqual(cfg.interval_sec, 1.5)
        self.assertTrue(cfg.dry_run)

    def test_invalid_proxy_port_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_config(["--proxy-port", "70000"])

    def test_invalid_interval_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_config(["--interval", "-1"])

    def test_invalid_domain_format_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_config(["--domain", "bank.lab"])

    def test_dry_run_exits_zero(self) -> None:
        rc = main(
            [
                "--dry-run",
                "--mode",
                "silent",
                "--targets",
                "10.10.0.10",
                "--domain",
                "shop.lab=10.10.0.66",
            ]
        )
        self.assertEqual(rc, 0)

    def test_dns_spoof_role_default(self) -> None:
        cfg = parse_config([])
        from nettool.config import DnsSpoofRole
        self.assertEqual(cfg.dns_spoof_role, DnsSpoofRole.CLIENT)

    def test_dns_spoof_role_resolver(self) -> None:
        cfg = parse_config(["--dns-spoof-role", "resolver"])
        from nettool.config import DnsSpoofRole
        self.assertEqual(cfg.dns_spoof_role, DnsSpoofRole.RESOLVER)

    def test_dns_spoof_role_invalid_choice_exits(self) -> None:
        with self.assertRaises(SystemExit):
            parse_config(["--dns-spoof-role", "authoritative"])


if __name__ == "__main__":
    unittest.main()
