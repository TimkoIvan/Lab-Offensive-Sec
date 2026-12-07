"""Typed configuration structures and validation for nettool."""

from dataclasses import dataclass, field
from enum import Enum


class OperationMode(str, Enum):
    """Operational profile controlling targeting scope and traffic aggressiveness."""

    SILENT = "silent"
    AGGRESSIVE = "aggressive"


class ModuleName(str, Enum):
    """Supported pipeline modules."""

    ARP = "arp"
    DNS = "dns"
    HTTP_PROXY = "http_proxy"


class DnsSpoofRole(str, Enum):
    """Which path the DNS module forges responses on.

    CLIENT:
        Forge on the client→resolver path. The tool impersonates the
        recursive resolver, so replies carry ``aa=0``. This is what the
        module does when ARP has positioned it between the victim host
        and the LAN resolver.

    RESOLVER:
        Forge on the resolver→authoritative path (Kaminsky-style cache
        poisoning). The tool impersonates the authoritative server, so
        replies carry ``aa=1``. Requires ARP to position the tool
        between the recursive resolver and the upstream authority.
    """

    CLIENT = "client"
    RESOLVER = "resolver"


@dataclass(frozen=True)
class LabToolConfig:
    """Validated runtime configuration parsed from CLI flags."""

    interface: str | None = None
    mode: OperationMode = OperationMode.SILENT
    modules: tuple[ModuleName, ...] = (
        ModuleName.ARP,
        ModuleName.DNS,
        ModuleName.HTTP_PROXY,
    )
    targets: tuple[str, ...] = ()
    gateway: str | None = None
    domains: dict[str, str] = field(default_factory=dict)
    dns_spoof_role: DnsSpoofRole = DnsSpoofRole.CLIENT
    proxy_port: int = 8080
    interval_sec: float = 2.0
    dry_run: bool = False
    log_level: str = "INFO"

    def validate(self) -> None:
        """Validate configuration bounds and required fields."""
        if not self.modules:
            raise ValueError("At least one module must be selected.")
        if not (1 <= self.proxy_port <= 65535):
            raise ValueError(
                f"proxy_port must be between 1 and 65535 (got {self.proxy_port})."
            )
        if self.interval_sec <= 0:
            raise ValueError(
                f"interval_sec must be positive (got {self.interval_sec})."
            )