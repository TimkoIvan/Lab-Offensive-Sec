"""Tests for the DNS module: domain mapping, response synthesis, lifecycle."""

import unittest
from unittest.mock import MagicMock, patch

from nettool.config import DnsSpoofRole, LabToolConfig, ModuleName


def _scapy_available() -> bool:
    try:
        import scapy.all  # noqa: F401
        return True
    except ImportError:
        return False


class TestDomainMapper(unittest.TestCase):
    def _mapper(self, mappings: dict[str, str]):
        from nettool.modules.dns import DomainMapper
        return DomainMapper(mappings)

    def test_exact_lookup(self) -> None:
        mapper = self._mapper({"shop.lab": "10.10.0.66"})
        self.assertEqual(mapper.lookup("shop.lab"), "10.10.0.66")

    def test_case_insensitive(self) -> None:
        mapper = self._mapper({"Shop.LAB": "10.10.0.66"})
        self.assertEqual(mapper.lookup("shop.lab"), "10.10.0.66")
        self.assertEqual(mapper.lookup("SHOP.LAB"), "10.10.0.66")

    def test_trailing_dot(self) -> None:
        mapper = self._mapper({"shop.lab.": "10.10.0.66"})
        self.assertEqual(mapper.lookup("shop.lab"), "10.10.0.66")
        self.assertEqual(mapper.lookup("shop.lab."), "10.10.0.66")
        self.assertEqual(mapper.lookup("shop.lab.."), "10.10.0.66")

    def test_bytes_input(self) -> None:
        mapper = self._mapper({"shop.lab": "10.10.0.66"})
        self.assertEqual(mapper.lookup(b"shop.lab"), "10.10.0.66")
        self.assertEqual(mapper.lookup(b"shop.lab."), "10.10.0.66")
        self.assertEqual(mapper.lookup(b"SHOP.LAB."), "10.10.0.66")

    def test_miss(self) -> None:
        mapper = self._mapper({"shop.lab": "10.10.0.66"})
        self.assertIsNone(mapper.lookup("other.lab"))
        self.assertIsNone(mapper.lookup("shop.lab.evil"))

    def test_empty(self) -> None:
        mapper = self._mapper({})
        self.assertEqual(len(mapper), 0)
        self.assertIsNone(mapper.lookup("shop.lab"))

    def test_invalid_entries_skipped(self) -> None:
        mapper = self._mapper({"": "10.0.0.1", "shop.lab": ""})
        self.assertEqual(len(mapper), 0)


@unittest.skipUnless(_scapy_available(), "Scapy not installed")
class TestResponseBuilder(unittest.TestCase):
    def _module(
        self,
        domains: dict[str, str] | None = None,
        role: DnsSpoofRole = DnsSpoofRole.CLIENT,
    ):
        from nettool.modules.dns import DnsModule
        cfg = LabToolConfig(
            modules=(ModuleName.DNS,),
            domains=domains or {},
            dns_spoof_role=role,
        )
        cfg.validate()
        module = DnsModule(config=cfg)
        module._scapy = __import__("scapy.all", fromlist=["all"])
        return module

    def test_response_fields(self) -> None:
        import scapy.all as scapy
        module = self._module({"shop.lab": "10.10.0.66"})
        query = (
            scapy.IP(src="10.10.0.10", dst="10.10.0.53")
            / scapy.UDP(sport=40000, dport=53)
            / scapy.DNS(
                id=0x1234,
                qr=0,
                rd=1,
                qd=scapy.DNSQR(qname="shop.lab", qtype="A", qclass="IN"),
            )
        )
        response = module._build_response(query, query[scapy.DNS], "10.10.0.66")
        rebuilt = scapy.IP(bytes(response))
        self.assertEqual(rebuilt[scapy.IP].src, "10.10.0.53")
        self.assertEqual(rebuilt[scapy.IP].dst, "10.10.0.10")
        self.assertEqual(rebuilt[scapy.UDP].sport, 53)
        self.assertEqual(rebuilt[scapy.UDP].dport, 40000)
        self.assertEqual(rebuilt[scapy.DNS].id, 0x1234)
        self.assertEqual(rebuilt[scapy.DNS].qr, 1)
        self.assertEqual(rebuilt[scapy.DNS].aa, 0)
        self.assertEqual(rebuilt[scapy.DNS].an.rdata, "10.10.0.66")
        self.assertEqual(rebuilt[scapy.DNS].an.type, 1)  # A record

    def test_qname_preserved(self) -> None:
        import scapy.all as scapy
        module = self._module({"shop.lab": "10.10.0.66"})
        query = (
            scapy.IP(src="10.10.0.10", dst="10.10.0.53")
            / scapy.UDP(sport=40000, dport=53)
            / scapy.DNS(
                id=0x5678,
                qr=0,
                qd=scapy.DNSQR(qname="shop.lab", qtype="A", qclass="IN"),
            )
        )
        response = module._build_response(query, query[scapy.DNS], "10.10.0.66")
        rebuilt = scapy.IP(bytes(response))
        self.assertEqual(rebuilt[scapy.DNS].qd.qname, b"shop.lab.")

    def test_aa_matches_configured_role(self) -> None:
        """aa must mirror the impersonated identity, not the packet direction."""
        import scapy.all as scapy
        query = (
            scapy.IP(src="10.10.0.10", dst="10.10.0.53")
            / scapy.UDP(sport=40000, dport=53)
            / scapy.DNS(
                id=0x1234,
                qr=0,
                qd=scapy.DNSQR(qname="shop.lab", qtype="A", qclass="IN"),
            )
        )
        cases = [
            (DnsSpoofRole.CLIENT, 0),    # impersonate resolver -> aa=0
            (DnsSpoofRole.RESOLVER, 1),  # impersonate authority -> aa=1
        ]
        for role, expected_aa in cases:
            with self.subTest(role=role.value):
                module = self._module({"shop.lab": "10.10.0.66"}, role=role)
                response = module._build_response(
                    query, query[scapy.DNS], "10.10.0.66"
                )
                rebuilt = scapy.IP(bytes(response))
                self.assertEqual(
                    rebuilt[scapy.DNS].aa,
                    expected_aa,
                    f"aa mismatch for role={role.value}",
                )


@unittest.skipUnless(_scapy_available(), "Scapy not installed")
class TestPacketHandling(unittest.TestCase):
    def _module(self, domains: dict[str, str]):
        from nettool.modules.dns import DnsModule
        cfg = LabToolConfig(modules=(ModuleName.DNS,), domains=domains)
        cfg.validate()
        module = DnsModule(config=cfg)
        module._scapy = __import__("scapy.all", fromlist=["all"])
        return module

    def test_non_matching_query_accepted(self) -> None:
        import scapy.all as scapy
        module = self._module({"shop.lab": "10.10.0.66"})
        query = (
            scapy.IP(src="10.10.0.10", dst="10.10.0.53")
            / scapy.UDP(sport=40000, dport=53)
            / scapy.DNS(id=1, qr=0, qd=scapy.DNSQR(qname="other.lab"))
        )
        packet = MagicMock()
        packet.get_payload.return_value = bytes(query)
        module._handle_packet(packet)
        packet.accept.assert_called_once()
        packet.drop.assert_not_called()

    def test_matching_query_dropped(self) -> None:
        import scapy.all as scapy
        module = self._module({"shop.lab": "10.10.0.66"})
        query = (
            scapy.IP(src="10.10.0.10", dst="10.10.0.53")
            / scapy.UDP(sport=40000, dport=53)
            / scapy.DNS(id=1, qr=0, qd=scapy.DNSQR(qname="shop.lab"))
        )
        packet = MagicMock()
        packet.get_payload.return_value = bytes(query)
        with patch.object(module, "_send_response") as mock_send:
            module._handle_packet(packet)
        packet.drop.assert_called_once()
        packet.accept.assert_not_called()
        mock_send.assert_called_once()

    def test_response_packet_accepted(self) -> None:
        import scapy.all as scapy
        module = self._module({"shop.lab": "10.10.0.66"})
        # qr=1 is a response; must be accepted, never forged.
        response = (
            scapy.IP(src="10.10.0.53", dst="10.10.0.10")
            / scapy.UDP(sport=53, dport=40000)
            / scapy.DNS(id=1, qr=1, qd=scapy.DNSQR(qname="shop.lab"))
        )
        packet = MagicMock()
        packet.get_payload.return_value = bytes(response)
        module._handle_packet(packet)
        packet.accept.assert_called_once()
        packet.drop.assert_not_called()


class TestLifecycle(unittest.TestCase):
    def _cfg(self, domains: dict[str, str] | None = None) -> LabToolConfig:
        return LabToolConfig(modules=(ModuleName.DNS,), domains=domains or {})

    @patch("nettool.modules.dns.SystemStateGuard")
    @patch("nettool.modules.dns._load_scapy")
    def test_setup_enters_guard(
        self, mock_scapy: MagicMock, mock_guard_cls: MagicMock
    ) -> None:
        from nettool.modules.dns import DnsModule
        mock_guard = MagicMock()
        mock_guard_cls.return_value = mock_guard

        module = DnsModule(config=self._cfg({"shop.lab": "10.10.0.66"}))
        module.setup()

        mock_guard_cls.assert_called_once()
        kwargs = mock_guard_cls.call_args.kwargs
        self.assertTrue(kwargs["enable_dns_nfqueue"])
        self.assertFalse(kwargs["enable_http_redirect"])
        self.assertEqual(kwargs["queue_num"], 0)
        mock_guard.__enter__.assert_called_once()

    @patch("nettool.modules.dns.SystemStateGuard")
    @patch("nettool.modules.dns._load_scapy")
    def test_cleanup_exits_guard(
        self, mock_scapy: MagicMock, mock_guard_cls: MagicMock
    ) -> None:
        from nettool.modules.dns import DnsModule
        mock_guard = MagicMock()
        mock_guard_cls.return_value = mock_guard

        module = DnsModule(config=self._cfg())
        module.setup()
        module.cleanup()

        mock_guard.__exit__.assert_called_once()

    @patch("nettool.modules.dns._load_netfilterqueue")
    @patch("nettool.modules.dns._load_scapy")
    @patch("nettool.modules.dns.SystemStateGuard")
    def test_start_binds_queue(
        self,
        mock_guard_cls: MagicMock,
        mock_scapy: MagicMock,
        mock_nfq_loader: MagicMock,
    ) -> None:
        from nettool.modules.dns import DnsModule
        mock_guard_cls.return_value = MagicMock()
        mock_nfq = MagicMock()
        mock_nfq_loader.return_value = mock_nfq

        module = DnsModule(config=self._cfg())
        module.setup()
        module.start()

        mock_nfq.NetfilterQueue.assert_called_once()
        instance = mock_nfq.NetfilterQueue.return_value
        instance.bind.assert_called_once()
        self.assertEqual(instance.bind.call_args.args[0], 0)

        module.stop()
        instance.unbind.assert_called_once()


if __name__ == "__main__":
    unittest.main()
