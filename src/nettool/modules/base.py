"""Abstract lifecycle contract shared by all pipeline modules."""

from abc import ABC, abstractmethod
from types import TracebackType

from nettool.config import LabToolConfig
from nettool.network.discovery import NetworkContext


class BaseModule(ABC):
    """Base lifecycle interface for pluggable network modules."""

    name: str = "base"

    def __init__(
        self,
        config: LabToolConfig,
        context: NetworkContext | None = None,
    ) -> None:
        self.config = config
        self.context = context

    @abstractmethod
    def setup(self) -> None:
        """Prepare prerequisites before starting background workers."""

    @abstractmethod
    def start(self) -> None:
        """Start module processing (threads, sniffers, or proxies)."""

    @abstractmethod
    def stop(self) -> None:
        """Signal module workers to stop cleanly."""

    @abstractmethod
    def cleanup(self) -> None:
        """Restore any modified network/host state."""

    def __enter__(self) -> "BaseModule":
        self.setup()
        try:
            self.start()
        except Exception:
            try:
                self.cleanup()
            except Exception:
                pass
            raise
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        try:
            self.stop()
        finally:
            self.cleanup()
