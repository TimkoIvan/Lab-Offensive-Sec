"""LAN topology discovery for plug-and-play environment adaptation."""

from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
import logging
import re
import subprocess
from typing import Any

logger = logging.getLogger("nettool.discovery")

BROADCAST_MAC = "ff:ff:ff:ff:ff:ff"


@dataclass(frozen=True)
class HostInfo:
    """Represents a discovered LAN host."""

    ip: str
    mac: str


@dataclass(frozen=True)
class NetworkContext:
    """Runtime network parameters discovered on the active local subnet."""

    interface: str
    local_ip: str
    local_mac: str
    subnet_cidr: str
    gateway_ip: str
    gateway_mac: str
    hosts: list[HostInfo] = field(default_factory=list)


def _load_scapy() -> Any:
    """Import Scapy lazily so CLI/config tests can run without Scapy installed."""
    try:
        import scapy.all as scapy  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError(
            "Scapy is required for network discovery. Install dependencies or run inside tool-node."
        ) from exc
    return scapy


def _run_ip_command(args: list[str]) -> str:
    """Run an `ip` command and return stdout, or an empty string on failure."""
    try:
        result = subprocess.run(
            ["ip", *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _resolve_mac(interface: str, target_ip: str, timeout: float = 2.0) -> str:
    """Resolve the MAC address for `target_ip` on `interface` via ARP."""
    scapy = _load_scapy()
    packet = scapy.Ether(dst=BROADCAST_MAC) / scapy.ARP(pdst=target_ip)
    answered, _ = scapy.srp(
        packet,
        iface=interface,
        timeout=timeout,
        retry=1,
        verbose=False,
    )
    for _, response in answered:
        mac = getattr(response, "hwsrc", None) or response[scapy.Ether].src
        if mac:
            return str(mac).lower()
    raise RuntimeError(
        f"Failed to resolve MAC address for {target_ip} on interface '{interface}'."
    )


def _get_interface_address_info(interface: str) -> tuple[str, str, str]:
    """Return `(local_ip, local_mac, subnet_cidr)` for `interface`."""
    scapy = _load_scapy()

    local_mac = str(scapy.get_if_hwaddr(interface)).lower()
    if not local_mac or local_mac == "00:00:00:00:00:00":
        try:
            with open(f"/sys/class/net/{interface}/address", encoding="utf-8") as fh:
                local_mac = fh.read().strip().lower()
        except OSError:
            pass

    if not local_mac or local_mac == "00:00:00:00:00:00":
        raise RuntimeError(f"Could not determine MAC address for interface '{interface}'.")

    # Prefer `ip -o -4 addr show` as it directly reports IP + prefix length.
    ip_out = _run_ip_command(["-o", "-4", "addr", "show", "dev", interface, "scope", "global"])
    match = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+/\d+)", ip_out)
    if match:
        iface_addr = ipaddress.IPv4Interface(match.group(1))
        return str(iface_addr.ip), local_mac, str(iface_addr.network)

    # Fallback to Scapy's routing table.
    local_ip = str(scapy.get_if_addr(interface))
    if local_ip and local_ip != "0.0.0.0":
        for net_int, mask_int, gw, iface_name, _, _ in scapy.conf.route.routes:
            if iface_name == interface and gw == "0.0.0.0" and net_int != 0 and mask_int != 0:
                net_ip = scapy.ltoa(net_int)
                mask_ip = scapy.ltoa(mask_int)
                network = ipaddress.IPv4Network(f"{net_ip}/{mask_ip}", strict=False)
                if ipaddress.IPv4Address(local_ip) in network:
                    return local_ip, local_mac, str(network)

    raise RuntimeError(f"Could not determine IPv4 address and subnet for interface '{interface}'.")


def detect_interface() -> str:
    """Detect the active non-loopback network interface automatically."""
    scapy = _load_scapy()

    # 1. Check Scapy's default route for 0.0.0.0.
    try:
        iface, _, _ = scapy.conf.route.route("0.0.0.0")
        if iface and iface != "lo":
            return str(iface)
    except Exception:
        pass

    # 2. Check `ip route show default`.
    route_out = _run_ip_command(["-o", "route", "show", "default"])
    match = re.search(r"\bdev\s+(\S+)", route_out)
    if match and match.group(1) != "lo":
        return match.group(1)

    # 3. Fallback: first non-loopback interface with a global IPv4 address.
    addr_out = _run_ip_command(["-o", "-4", "addr", "show", "up", "scope", "global"])
    for line in addr_out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] != "lo":
            return parts[1]

    raise RuntimeError("Could not auto-detect an active non-loopback network interface.")


def get_default_gateway(interface: str) -> tuple[str, str]:
    """Return `(gateway_ip, gateway_mac)` for the active subnet on `interface`."""
    scapy = _load_scapy()
    gateway_ip: str | None = None

    # 1. Inspect Scapy routing table for a default route on `interface`.
    for net_int, mask_int, gw, iface_name, _, _ in scapy.conf.route.routes:
        if iface_name == interface and net_int == 0 and mask_int == 0 and gw != "0.0.0.0":
            gateway_ip = str(gw)
            break

    # 2. Fallback to `ip route show default dev <interface>`.
    if not gateway_ip:
        route_out = _run_ip_command(["-o", "route", "show", "default", "dev", interface])
        match = re.search(r"\bvia\s+(\d+\.\d+\.\d+\.\d+)", route_out)
        if match:
            gateway_ip = match.group(1)

    if not gateway_ip:
        raise RuntimeError(f"No default gateway found for interface '{interface}'.")

    gateway_mac = _resolve_mac(interface, gateway_ip)
    return gateway_ip, gateway_mac


def discover_hosts(interface: str, subnet_cidr: str) -> list[HostInfo]:
    """Discover active LAN hosts within `subnet_cidr` on `interface`."""
    scapy = _load_scapy()
    network = ipaddress.IPv4Network(subnet_cidr, strict=False)

    packet = scapy.Ether(dst=BROADCAST_MAC) / scapy.ARP(pdst=str(network))
    answered, _ = scapy.srp(
        packet,
        iface=interface,
        timeout=2.0,
        retry=1,
        verbose=False,
    )

    seen: dict[str, HostInfo] = {}
    for _, response in answered:
        ip = str(response[scapy.ARP].psrc)
        mac = str(response[scapy.ARP].hwsrc).lower()
        if ip and mac and ip not in seen:
            seen[ip] = HostInfo(ip=ip, mac=mac)

    return sorted(seen.values(), key=lambda h: ipaddress.IPv4Address(h.ip))


def build_network_context(
    interface: str | None = None,
    gateway: str | None = None,
) -> NetworkContext:
    """Build a complete `NetworkContext` for the current LAN environment."""
    iface = interface or detect_interface()
    local_ip, local_mac, subnet_cidr = _get_interface_address_info(iface)

    if gateway:
        gateway_ip = gateway
        gateway_mac = _resolve_mac(iface, gateway_ip)
    else:
        gateway_ip, gateway_mac = get_default_gateway(iface)

    discovered = discover_hosts(iface, subnet_cidr)
    hosts = [host for host in discovered if host.ip != local_ip]

    logger.debug(
        "Discovered context: iface=%s local=%s (%s) subnet=%s gw=%s (%s) hosts=%d",
        iface,
        local_ip,
        local_mac,
        subnet_cidr,
        gateway_ip,
        gateway_mac,
        len(hosts),
    )

    return NetworkContext(
        interface=iface,
        local_ip=local_ip,
        local_mac=local_mac,
        subnet_cidr=subnet_cidr,
        gateway_ip=gateway_ip,
        gateway_mac=gateway_mac,
        hosts=hosts,
    )
