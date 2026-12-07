"""Host OS forwarding and firewall state management."""

from __future__ import annotations

import logging
from pathlib import Path
import subprocess
from types import TracebackType

logger = logging.getLogger("nettool.system")

IP_FORWARD_PATH = Path("/proc/sys/net/ipv4/ip_forward")


class SystemStateError(RuntimeError):
    """Raised when reading or updating host forwarding/firewall state fails."""


def _run_command(
    args: list[str],
    *,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a system command and raise `SystemStateError` on failure."""
    try:
        return subprocess.run(
            args,
            input=input_text,
            text=True,
            capture_output=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise SystemStateError(f"Required system binary not found: {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        detail = f": {stderr}" if stderr else ""
        raise SystemStateError(
            f"Command `{' '.join(args)}` failed with exit code {exc.returncode}{detail}"
        ) from exc


def get_ip_forwarding(*, path: Path = IP_FORWARD_PATH) -> bool:
    """Read current kernel IPv4 forwarding state from `/proc/sys/net/ipv4/ip_forward`."""
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise SystemStateError(f"Failed to read IP forwarding state from {path}: {exc}") from exc

    if raw not in {"0", "1"}:
        raise SystemStateError(f"Unexpected ip_forward value {raw!r} in {path}")
    return raw == "1"


def set_ip_forwarding(enabled: bool, *, path: Path = IP_FORWARD_PATH) -> bool | None:
    """Toggle kernel IPv4 forwarding (`/proc/sys/net/ipv4/ip_forward`).

    Returns the previous value if a change was actually written, or ``None``
    if the file was already in the desired state (nothing to restore later).

    Inside Docker containers ``/proc/sys`` is mounted read-only, so a write
    will raise ``EROFS``.  In that case callers must ensure the desired
    value is present at container creation time, e.g. via compose::

        sysctls:
          - net.ipv4.ip_forward=1
    """
    previous = get_ip_forwarding(path=path)
    if previous == enabled:
        logger.debug(
            "%s already at %d; leaving untouched.", path, int(enabled)
        )
        return None

    target_value = "1" if enabled else "0"
    try:
        path.write_text(f"{target_value}\n", encoding="utf-8")
    except OSError as exc:
        raise SystemStateError(
            f"Failed to set IP forwarding to {target_value} in {path}: {exc}. "
            f"Inside Docker, /proc/sys is read-only; set "
            f"`sysctls: [net.ipv4.ip_forward=1]` on the tool-node service "
            f"in docker-compose.yml and recreate the container."
        ) from exc

    logger.info("Set %s=%s (was %s)", path, target_value, int(previous))
    return previous


class SystemStateGuard:
    """Context manager to snapshot and restore sysctl and iptables rules on exit."""

    def __init__(
        self,
        proxy_port: int = 8080,
        *,
        enable_dns_nfqueue: bool = True,
        enable_http_redirect: bool = True,
        queue_num: int = 0,
        ip_forward_path: Path = IP_FORWARD_PATH,
    ) -> None:
        if not (1 <= proxy_port <= 65535):
            raise ValueError(f"proxy_port must be between 1 and 65535 (got {proxy_port}).")
        if queue_num < 0:
            raise ValueError(f"queue_num must be non-negative (got {queue_num}).")

        self.proxy_port = proxy_port
        self.enable_dns_nfqueue = enable_dns_nfqueue
        self.enable_http_redirect = enable_http_redirect
        self.queue_num = queue_num
        self.ip_forward_path = ip_forward_path

        self._active = False
        self._previous_ip_forward: bool | None = None
        self._iptables_snapshot: str | None = None
        self._applied_rules: list[tuple[str, str, list[str]]] = []

    def _build_rules(self) -> list[tuple[str, str, list[str]]]:
        """Return `(table, chain, rule_args)` tuples to insert on entry."""
        rules: list[tuple[str, str, list[str]]] = []
        if self.enable_dns_nfqueue:
            rules.append(
                (
                    "filter",
                    "FORWARD",
                    [
                        "-p",
                        "udp",
                        "--dport",
                        "53",
                        "-j",
                        "NFQUEUE",
                        "--queue-num",
                        str(self.queue_num),
                    ],
                )
            )
        if self.enable_http_redirect:
            rules.append(
                (
                    "nat",
                    "PREROUTING",
                    [
                        "-p",
                        "tcp",
                        "--dport",
                        "80",
                        "-j",
                        "REDIRECT",
                        "--to-ports",
                        str(self.proxy_port),
                    ],
                )
            )
        return rules

    def _snapshot_iptables(self) -> str:
        """Capture full IPv4 iptables state via `iptables-save`."""
        result = _run_command(["iptables-save"])
        return result.stdout

    def _apply_rule(self, table: str, chain: str, rule_args: list[str]) -> None:
        """Insert a single iptables rule at the top of `chain` in `table`."""
        _run_command(["iptables", "-t", table, "-I", chain, "1", *rule_args])
        self._applied_rules.append((table, chain, rule_args))

    def _delete_applied_rules(self) -> list[Exception]:
        """Remove individually tracked rules in reverse order."""
        errors: list[Exception] = []
        while self._applied_rules:
            table, chain, rule_args = self._applied_rules.pop()
            try:
                _run_command(["iptables", "-t", table, "-D", chain, *rule_args])
            except Exception as exc:  # noqa: BLE001
                logger.error(
                    "Failed to delete iptables rule (-t %s -D %s %s): %s",
                    table,
                    chain,
                    " ".join(rule_args),
                    exc,
                )
                errors.append(exc)
        return errors

    def _restore_state(self) -> list[Exception]:
        """Restore snapshotted iptables rules and original ip_forward value."""
        errors: list[Exception] = []

        if self._iptables_snapshot is not None:
            try:
                _run_command(["iptables-restore"], input_text=self._iptables_snapshot)
                self._applied_rules.clear()
                logger.info("Restored iptables snapshot.")
            except Exception as exc:  # noqa: BLE001
                logger.error("iptables-restore failed (%s); falling back to rule deletion.", exc)
                errors.append(exc)
                errors.extend(self._delete_applied_rules())
            finally:
                self._iptables_snapshot = None
        elif self._applied_rules:
            errors.extend(self._delete_applied_rules())

        if self._previous_ip_forward is not None:
            previous = self._previous_ip_forward
            self._previous_ip_forward = None
            try:
                set_ip_forwarding(previous, path=self.ip_forward_path)
            except Exception as exc:  # noqa: BLE001
                logger.error("Failed to restore ip_forward to %s: %s", previous, exc)
                errors.append(exc)

        self._active = False
        return errors

    def __enter__(self) -> SystemStateGuard:
        """Snapshot current forwarding/iptables state and apply required rules."""
        if self._active:
            raise RuntimeError("SystemStateGuard is already active.")

        try:
            self._iptables_snapshot = self._snapshot_iptables()
            self._previous_ip_forward = set_ip_forwarding(
                True, path=self.ip_forward_path
            )
            for table, chain, rule_args in self._build_rules():
                self._apply_rule(table, chain, rule_args)
            self._active = True
            return self
        except Exception:
            self._restore_state()
            raise

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Restore previously captured forwarding and iptables rules."""
        if not self._active and self._previous_ip_forward is None and self._iptables_snapshot is None:
            return

        errors = self._restore_state()
        if errors and exc_type is None:
            raise errors[0]
