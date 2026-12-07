"""Unified CLI entrypoint and orchestrator for nettool."""

import argparse
import signal
import sys
import threading
from contextlib import ExitStack

from nettool import __version__
from nettool.config import DnsSpoofRole, LabToolConfig, ModuleName, OperationMode
from nettool.modules import ArpModule, BaseModule, DnsModule, HttpProxyModule
from nettool.network.discovery import build_network_context
from nettool.utils.logger import setup_logger

MODULE_REGISTRY: dict[ModuleName, type[BaseModule]] = {
    ModuleName.ARP: ArpModule,
    ModuleName.DNS: DnsModule,
    ModuleName.HTTP_PROXY: HttpProxyModule,
}


def _split_csv_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    items: list[str] = []
    for raw in values:
        for part in raw.split(","):
            cleaned = part.strip()
            if cleaned:
                items.append(cleaned)
    return items


def _parse_modules(raw_modules: list[str] | None) -> tuple[ModuleName, ...]:
    tokens = _split_csv_list(raw_modules)
    if not tokens:
        return (ModuleName.ARP, ModuleName.DNS, ModuleName.HTTP_PROXY)

    parsed: list[ModuleName] = []
    valid_names = ", ".join(m.value for m in ModuleName)
    for token in tokens:
        try:
            mod = ModuleName(token.lower())
        except ValueError as exc:
            raise ValueError(
                f"Unknown module '{token}'. Expected one of: {valid_names}."
            ) from exc
        if mod not in parsed:
            parsed.append(mod)
    return tuple(parsed)


def _parse_domains(raw_domains: list[str] | None) -> dict[str, str]:
    mappings: dict[str, str] = {}
    for item in raw_domains or []:
        if "=" not in item:
            raise ValueError(
                f"Invalid --domain '{item}'. Expected format DOMAIN=IP."
            )
        domain, ip = item.split("=", 1)
        domain = domain.strip().lower()
        ip = ip.strip()
        if not domain or not ip:
            raise ValueError(
                f"Invalid --domain '{item}'. Both domain and IP must be non-empty."
            )
        mappings[domain] = ip
    return mappings


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for `nettool`."""
    parser = argparse.ArgumentParser(
        prog="nettool",
        description="2IC80 modular ARP, DNS, and HTTP-to-HTTPS lab tool.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "-i",
        "--interface",
        help="Network interface to use (auto-detected when omitted).",
    )
    parser.add_argument(
        "-m",
        "--mode",
        choices=[m.value for m in OperationMode],
        default=OperationMode.SILENT.value,
        help="Operational mode: silent (targeted/low-noise) or aggressive (all hosts).",
    )
    parser.add_argument(
        "--modules",
        action="append",
        help="Comma-separated or repeatable modules: arp,dns,http_proxy (default: all).",
    )
    parser.add_argument(
        "-t",
        "--targets",
        action="append",
        help="Comma-separated or repeatable target host IP(s).",
    )
    parser.add_argument(
        "-g",
        "--gateway",
        help="Override gateway IP (auto-detected from routing table when omitted).",
    )
    parser.add_argument(
        "-d",
        "--domain",
        dest="domains",
        action="append",
        metavar="DOMAIN=IP",
        help="Domain-to-IP mapping for DNS handling (repeatable).",
    )
    parser.add_argument(
        "--dns-spoof-role",
        choices=[r.value for r in DnsSpoofRole],
        default=DnsSpoofRole.CLIENT.value,
        help=(
            "DNS attack path: 'client' forges on the client->resolver path "
            "(impersonate resolver, aa=0); 'resolver' forges on the "
            "resolver->authoritative path (impersonate auth, aa=1). "
            "Default: client."
        ),
    )
    parser.add_argument(
        "--proxy-port",
        type=int,
        default=8080,
        help="Local port for the transparent HTTP proxy (default: 8080).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Periodic refresh interval in seconds (default: 2.0).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate arguments, print resolved configuration, and exit without running modules.",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging verbosity (default: INFO).",
    )
    return parser


def parse_config(argv: list[str] | None = None) -> LabToolConfig:
    """Parse CLI flags into a validated `LabToolConfig`."""
    parser = build_parser()
    args = parser.parse_args(argv)

    config = LabToolConfig(
        interface=args.interface,
        mode=OperationMode(args.mode),
        modules=_parse_modules(args.modules),
        targets=tuple(_split_csv_list(args.targets)),
        gateway=args.gateway,
        domains=_parse_domains(args.domains),
        dns_spoof_role=DnsSpoofRole(args.dns_spoof_role),
        proxy_port=args.proxy_port,
        interval_sec=args.interval,
        dry_run=args.dry_run,
        log_level=args.log_level,
    )
    config.validate()
    return config


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    try:
        config = parse_config(argv)
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    logger = setup_logger(config.log_level)

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received signal %s; shutting down cleanly...", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    if config.dry_run:
        logger.info("Dry-run configuration validated:")
        logger.info("  interface  = %s", config.interface or "auto")
        logger.info("  mode       = %s", config.mode.value)
        logger.info("  modules    = %s", [m.value for m in config.modules])
        logger.info("  targets    = %s", list(config.targets) or "auto")
        logger.info("  gateway    = %s", config.gateway or "auto")
        logger.info("  domains    = %s", config.domains or "{}")
        logger.info("  dns_role   = %s", config.dns_spoof_role.value)
        logger.info("  proxy_port = %d", config.proxy_port)
        logger.info("  interval   = %.2fs", config.interval_sec)
        return 0

    try:
        context = build_network_context(
            interface=config.interface,
            gateway=config.gateway,
        )
        with ExitStack() as stack:
            for mod_name in config.modules:
                module_cls = MODULE_REGISTRY[mod_name]
                stack.enter_context(module_cls(config=config, context=context))

            logger.info("Running modules (%s). Press Ctrl+C to stop.", config.mode.value)
            while not stop_event.is_set():
                stop_event.wait(timeout=0.5)
    except NotImplementedError as exc:
        logger.error("Stub reached — %s", exc)
        logger.error("Implement the discovery and module classes in src/nettool/ first.")
        return 1

    logger.info("Stopped cleanly.")
    return 0
