"""Unit tests for LAN topology discovery in `nettool.network.discovery`."""

import unittest
from unittest.mock import MagicMock, patch

from nettool.network.discovery import (
    HostInfo,
    NetworkContext,
    build_network_context,
    detect_interface,
    discover_hosts,
    get_default_gateway,
)


def _make_fake_scapy() -> MagicMock:
    scapy = MagicMock()
    scapy.Ether = MagicMock(return_value=MagicMock())
    scapy.ARP = MagicMock(return_value=MagicMock())
    scapy.Ether.return_value.__truediv__ = MagicMock(return_value=MagicMock())
    return scapy


class TestDiscovery(unittest.TestCase):
    def test_detect_interface_from_scapy_route(self) -> None:
        scapy = _make_fake_scapy()
        scapy.conf.route.route.return_value = ("eth0", "10.10.0.66", "10.10.0.1")

        with patch("nettool.network.discovery._load_scapy", return_value=scapy):
            self.assertEqual(detect_interface(), "eth0")

    def test_detect_interface_falls_back_to_ip_route(self) -> None:
        scapy = _make_fake_scapy()
        scapy.conf.route.route.return_value = ("lo", "127.0.0.1", "0.0.0.0")

        with (
            patch("nettool.network.discovery._load_scapy", return_value=scapy),
            patch(
                "nettool.network.discovery._run_ip_command",
                return_value="default via 192.168.50.1 dev eth1 proto kernel\n",
            ),
        ):
            self.assertEqual(detect_interface(), "eth1")

    def test_get_default_gateway_resolves_mac(self) -> None:
        scapy = _make_fake_scapy()
        scapy.conf.route.routes = [
            (0, 0, "10.10.0.1", "eth0", "10.10.0.66", 100),
        ]
        arp_reply = MagicMock()
        arp_reply.hwsrc = "AA:BB:CC:DD:EE:01"
        scapy.srp.return_value = ([(MagicMock(), arp_reply)], [])

        with patch("nettool.network.discovery._load_scapy", return_value=scapy):
            gw_ip, gw_mac = get_default_gateway("eth0")

        self.assertEqual(gw_ip, "10.10.0.1")
        self.assertEqual(gw_mac, "aa:bb:cc:dd:ee:01")

    def test_discover_hosts_deduplicates_and_sorts(self) -> None:
        scapy = _make_fake_scapy()

        def make_resp(ip: str, mac: str) -> tuple[MagicMock, dict[object, MagicMock]]:
            arp_layer = MagicMock(psrc=ip, hwsrc=mac)
            return MagicMock(), {scapy.ARP: arp_layer}

        scapy.srp.return_value = (
            [
                make_resp("10.10.0.20", "02:42:0A:0A:00:14"),
                make_resp("10.10.0.10", "02:42:0A:0A:00:0A"),
                make_resp("10.10.0.20", "02:42:0A:0A:00:14"),
            ],
            [],
        )

        with patch("nettool.network.discovery._load_scapy", return_value=scapy):
            hosts = discover_hosts("eth0", "10.10.0.0/24")

        self.assertEqual(
            hosts,
            [
                HostInfo(ip="10.10.0.10", mac="02:42:0a:0a:00:0a"),
                HostInfo(ip="10.10.0.20", mac="02:42:0a:0a:00:14"),
            ],
        )

    def test_build_network_context_excludes_local_ip(self) -> None:
        with (
            patch("nettool.network.discovery.detect_interface", return_value="eth0"),
            patch(
                "nettool.network.discovery._get_interface_address_info",
                return_value=("192.168.50.66", "02:42:c0:a8:32:42", "192.168.50.0/24"),
            ),
            patch(
                "nettool.network.discovery.get_default_gateway",
                return_value=("192.168.50.1", "02:42:c0:a8:32:01"),
            ),
            patch(
                "nettool.network.discovery.discover_hosts",
                return_value=[
                    HostInfo(ip="192.168.50.1", mac="02:42:c0:a8:32:01"),
                    HostInfo(ip="192.168.50.10", mac="02:42:c0:a8:32:0a"),
                    HostInfo(ip="192.168.50.66", mac="02:42:c0:a8:32:42"),
                ],
            ),
        ):
            ctx = build_network_context()

        self.assertIsInstance(ctx, NetworkContext)
        self.assertEqual(ctx.interface, "eth0")
        self.assertEqual(ctx.local_ip, "192.168.50.66")
        self.assertEqual(ctx.subnet_cidr, "192.168.50.0/24")
        self.assertEqual(ctx.gateway_ip, "192.168.50.1")
        self.assertEqual(
            ctx.hosts,
            [
                HostInfo(ip="192.168.50.1", mac="02:42:c0:a8:32:01"),
                HostInfo(ip="192.168.50.10", mac="02:42:c0:a8:32:0a"),
            ],
        )

    def test_build_network_context_with_explicit_overrides(self) -> None:
        with (
            patch(
                "nettool.network.discovery._get_interface_address_info",
                return_value=("10.10.0.66", "02:42:0a:0a:00:42", "10.10.0.0/24"),
            ),
            patch(
                "nettool.network.discovery._resolve_mac",
                return_value="02:42:0a:0a:00:fe",
            ) as resolve_mock,
            patch("nettool.network.discovery.discover_hosts", return_value=[]),
        ):
            ctx = build_network_context(interface="eth0", gateway="10.10.0.254")

        resolve_mock.assert_called_once_with("eth0", "10.10.0.254")
        self.assertEqual(ctx.gateway_ip, "10.10.0.254")
        self.assertEqual(ctx.gateway_mac, "02:42:0a:0a:00:fe")

    def test_get_default_gateway_raises_when_missing(self) -> None:
        scapy = _make_fake_scapy()
        scapy.conf.route.routes = []

        with (
            patch("nettool.network.discovery._load_scapy", return_value=scapy),
            patch("nettool.network.discovery._run_ip_command", return_value=""),
        ):
            with self.assertRaises(RuntimeError):
                get_default_gateway("eth0")


if __name__ == "__main__":
    unittest.main()
