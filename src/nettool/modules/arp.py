"""ARP module skeleton for Layer-2 path positioning and cache maintenance."""

from nettool.modules.base import BaseModule


class ArpModule(BaseModule):
    """Handles target selection, periodic cache refresh, and ARP restoration.

    Responsibilities to implement:
    - Target all discovered LAN peers in `aggressive` mode, or only configured
      `config.targets` in `silent` mode with reduced refresh cadence.
    - Maintain bidirectional path positioning using `context.gateway_ip`/`gateway_mac`.
    - Restore genuine IP<->MAC bindings across peers during `cleanup()`.
    """

    name = "arp"

    def setup(self) -> None:
        """TODO: Resolve target MACs and verify kernel forwarding is enabled."""
        raise NotImplementedError("ArpModule.setup() is not implemented yet.")

    def start(self) -> None:
        """TODO: Start background periodic refresh loop according to `config.mode`."""
        raise NotImplementedError("ArpModule.start() is not implemented yet.")

    def stop(self) -> None:
        """TODO: Signal the ARP background thread to terminate."""
        raise NotImplementedError("ArpModule.stop() is not implemented yet.")

    def cleanup(self) -> None:
        """TODO: Broadcast corrective ARP frames to restore original neighbor tables."""
        raise NotImplementedError("ArpModule.cleanup() is not implemented yet.")
