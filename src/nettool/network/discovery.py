"""LAN topology discovery interfaces for plug-and-play environment adaptation."""

from dataclasses import dataclass, field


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


def detect_interface() -> str:
    """Detect the active non-loopback network interface automatically.

    TODO: Implement using Scapy routing table / `ip route` inspection.
    """
    raise NotImplementedError("network.discovery.detect_interface() is not implemented yet.")


def get_default_gateway(interface: str) -> tuple[str, str]:
    """Return `(gateway_ip, gateway_mac)` for the active subnet on `interface`.

    TODO: Read default route for `interface` and resolve its MAC via ARP.
    """
    raise NotImplementedError("network.discovery.get_default_gateway() is not implemented yet.")


def discover_hosts(interface: str, subnet_cidr: str) -> list[HostInfo]:
    """Discover active LAN hosts within `subnet_cidr` on `interface`.

    TODO: Send ARP probes across `subnet_cidr` and collect responding IP/MAC pairs.
    """
    raise NotImplementedError("network.discovery.discover_hosts() is not implemented yet.")


def build_network_context(
    interface: str | None = None,
    gateway: str | None = None,
) -> NetworkContext:
    """Build a `NetworkContext` for the current LAN environment.

    ponytail: minimal version — takes the interface/gateway from CLI flags and
    pulls local IP/MAC and the default gateway from scapy's routing table. Leaves
    `hosts` empty (silent mode uses `config.targets`); implement the per-field
    discovery stubs above for aggressive-mode host sweeps and auto-detection.
    """
    from scapy.all import conf, get_if_addr, get_if_hwaddr

    iface = interface or conf.iface
    if gateway is None:
        _, _, gateway = conf.route.route("0.0.0.0")  # default-route gateway ip
    local_ip = get_if_addr(iface)

    return NetworkContext(
        interface=str(iface),
        local_ip=local_ip,
        local_mac=get_if_hwaddr(iface),
        subnet_cidr="",
        gateway_ip=gateway,
        gateway_mac="",  # resolved by the ARP module via ARP request
        hosts=[],
    )
