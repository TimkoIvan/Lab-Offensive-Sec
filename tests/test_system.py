"""Unit tests for host forwarding and firewall state management in `nettool.network.system`."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

from nettool.network.system import (
    SystemStateError,
    SystemStateGuard,
    get_ip_forwarding,
    set_ip_forwarding,
)


class TestIpForwarding(unittest.TestCase):
    def test_get_and_set_ip_forwarding_restores_previous_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("0\n", encoding="utf-8")

            self.assertFalse(get_ip_forwarding(path=ip_forward_file))

            prev = set_ip_forwarding(True, path=ip_forward_file)
            self.assertFalse(prev)
            self.assertEqual(ip_forward_file.read_text(encoding="utf-8"), "1\n")
            self.assertTrue(get_ip_forwarding(path=ip_forward_file))

            prev2 = set_ip_forwarding(prev, path=ip_forward_file)
            self.assertTrue(prev2)
            self.assertEqual(ip_forward_file.read_text(encoding="utf-8"), "0\n")

    def test_get_ip_forwarding_rejects_invalid_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("2\n", encoding="utf-8")

            with self.assertRaises(SystemStateError):
                get_ip_forwarding(path=ip_forward_file)

    def test_get_ip_forwarding_missing_file_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "does_not_exist"
            with self.assertRaises(SystemStateError):
                get_ip_forwarding(path=missing)


class TestSystemStateGuard(unittest.TestCase):
    def test_invalid_constructor_arguments_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SystemStateGuard(proxy_port=0)
        with self.assertRaises(ValueError):
            SystemStateGuard(proxy_port=70000)
        with self.assertRaises(ValueError):
            SystemStateGuard(queue_num=-1)

    def test_enter_and_exit_snapshots_applies_and_restores(self) -> None:
        snapshot = "*filter\n:FORWARD ACCEPT [0:0]\nCOMMIT\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("0\n", encoding="utf-8")

            def fake_run(
                args: list[str],
                *,
                input_text: str | None = None,
            ) -> subprocess.CompletedProcess[str]:
                if args == ["iptables-save"]:
                    return subprocess.CompletedProcess(args, 0, stdout=snapshot, stderr="")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            with patch("nettool.network.system._run_command", side_effect=fake_run) as mock_run:
                guard = SystemStateGuard(
                    proxy_port=8443,
                    queue_num=2,
                    ip_forward_path=ip_forward_file,
                )
                with guard:
                    self.assertTrue(get_ip_forwarding(path=ip_forward_file))

                self.assertFalse(get_ip_forwarding(path=ip_forward_file))
                self.assertEqual(
                    mock_run.call_args_list,
                    [
                        call(["iptables-save"]),
                        call(
                            [
                                "iptables",
                                "-t",
                                "filter",
                                "-I",
                                "FORWARD",
                                "1",
                                "-p",
                                "udp",
                                "--dport",
                                "53",
                                "-j",
                                "NFQUEUE",
                                "--queue-num",
                                "2",
                            ]
                        ),
                        call(
                            [
                                "iptables",
                                "-t",
                                "nat",
                                "-I",
                                "PREROUTING",
                                "1",
                                "-p",
                                "tcp",
                                "--dport",
                                "80",
                                "-j",
                                "REDIRECT",
                                "--to-ports",
                                "8443",
                            ]
                        ),
                        call(["iptables-restore"], input_text=snapshot),
                    ],
                )

    def test_preserves_preexisting_ip_forward_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("1\n", encoding="utf-8")

            with patch(
                "nettool.network.system._run_command",
                return_value=subprocess.CompletedProcess([], 0, stdout="*filter\nCOMMIT\n", stderr=""),
            ):
                with SystemStateGuard(
                    enable_dns_nfqueue=False,
                    enable_http_redirect=False,
                    ip_forward_path=ip_forward_file,
                ):
                    self.assertTrue(get_ip_forwarding(path=ip_forward_file))

                self.assertTrue(get_ip_forwarding(path=ip_forward_file))

    def test_restores_state_when_body_raises(self) -> None:
        snapshot = "*nat\nCOMMIT\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("0\n", encoding="utf-8")

            def fake_run(
                args: list[str],
                *,
                input_text: str | None = None,
            ) -> subprocess.CompletedProcess[str]:
                if args == ["iptables-save"]:
                    return subprocess.CompletedProcess(args, 0, stdout=snapshot, stderr="")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            with patch("nettool.network.system._run_command", side_effect=fake_run) as mock_run:
                with self.assertRaises(RuntimeError):
                    with SystemStateGuard(ip_forward_path=ip_forward_file):
                        self.assertTrue(get_ip_forwarding(path=ip_forward_file))
                        raise RuntimeError("boom")

                self.assertFalse(get_ip_forwarding(path=ip_forward_file))
                self.assertEqual(
                    mock_run.call_args_list[-1],
                    call(["iptables-restore"], input_text=snapshot),
                )

    def test_partial_enter_failure_rolls_back_prior_changes(self) -> None:
        snapshot = "*filter\nCOMMIT\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("0\n", encoding="utf-8")

            def fake_run(
                args: list[str],
                *,
                input_text: str | None = None,
            ) -> subprocess.CompletedProcess[str]:
                if args == ["iptables-save"]:
                    return subprocess.CompletedProcess(args, 0, stdout=snapshot, stderr="")
                if args[:4] == ["iptables", "-t", "nat", "-I"]:
                    raise SystemStateError("iptables nat failed")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            with patch("nettool.network.system._run_command", side_effect=fake_run) as mock_run:
                guard = SystemStateGuard(ip_forward_path=ip_forward_file)
                with self.assertRaises(SystemStateError):
                    guard.__enter__()

                self.assertFalse(get_ip_forwarding(path=ip_forward_file))
                self.assertIn(
                    call(["iptables-restore"], input_text=snapshot),
                    mock_run.call_args_list,
                )

    def test_restore_failure_falls_back_to_rule_deletion_and_restores_ip_forward(self) -> None:
        snapshot = "*filter\nCOMMIT\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("0\n", encoding="utf-8")

            def fake_run(
                args: list[str],
                *,
                input_text: str | None = None,
            ) -> subprocess.CompletedProcess[str]:
                if args == ["iptables-save"]:
                    return subprocess.CompletedProcess(args, 0, stdout=snapshot, stderr="")
                if args == ["iptables-restore"]:
                    raise SystemStateError("restore failed")
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

            with patch("nettool.network.system._run_command", side_effect=fake_run) as mock_run:
                with self.assertRaises(SystemStateError):
                    with SystemStateGuard(proxy_port=8080, ip_forward_path=ip_forward_file):
                        pass

                self.assertFalse(get_ip_forwarding(path=ip_forward_file))
                self.assertIn(
                    call(
                        [
                            "iptables",
                            "-t",
                            "nat",
                            "-D",
                            "PREROUTING",
                            "-p",
                            "tcp",
                            "--dport",
                            "80",
                            "-j",
                            "REDIRECT",
                            "--to-ports",
                            "8080",
                        ]
                    ),
                    mock_run.call_args_list,
                )
                self.assertIn(
                    call(
                        [
                            "iptables",
                            "-t",
                            "filter",
                            "-D",
                            "FORWARD",
                            "-p",
                            "udp",
                            "--dport",
                            "53",
                            "-j",
                            "NFQUEUE",
                            "--queue-num",
                            "0",
                        ]
                    ),
                    mock_run.call_args_list,
                )

    def test_reentry_raises_and_double_exit_is_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ip_forward_file = Path(tmpdir) / "ip_forward"
            ip_forward_file.write_text("0\n", encoding="utf-8")

            with patch(
                "nettool.network.system._run_command",
                return_value=subprocess.CompletedProcess([], 0, stdout="*filter\nCOMMIT\n", stderr=""),
            ):
                guard = SystemStateGuard(
                    enable_dns_nfqueue=False,
                    enable_http_redirect=False,
                    ip_forward_path=ip_forward_file,
                )
                with guard:
                    with self.assertRaises(RuntimeError):
                        guard.__enter__()
                guard.__exit__(None, None, None)
