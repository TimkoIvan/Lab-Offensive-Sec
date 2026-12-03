"""Host OS forwarding and firewall state management stubs."""

from types import TracebackType


_IP_FORWARD = "/proc/sys/net/ipv4/ip_forward"


def set_ip_forwarding(enabled: bool) -> None:
    """Toggle kernel IPv4 forwarding (`/proc/sys/net/ipv4/ip_forward`)."""
    # ponytail: forces on/off rather than snapshotting; SystemStateGuard owns
    # full save/restore. Fine for the ARP MITM which only needs it on while active.
    with open(_IP_FORWARD, "w") as f:
        f.write("1" if enabled else "0")


class SystemStateGuard:
    """Context manager to snapshot and restore sysctl and iptables rules on exit."""

    def __init__(self, proxy_port: int = 8080) -> None:
        self.proxy_port = proxy_port

    def __enter__(self) -> "SystemStateGuard":
        """Snapshot current forwarding/iptables state and apply required rules.

        TODO: Implement state snapshot, forwarding toggle, and NFQUEUE/REDIRECT rules.
        """
        raise NotImplementedError("network.system.SystemStateGuard.__enter__() is not implemented yet.")

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Restore previously captured forwarding and iptables rules.

        TODO: Ensure all temporary firewall rules and sysctl changes are rolled back.
        """
        raise NotImplementedError("network.system.SystemStateGuard.__exit__() is not implemented yet.")
