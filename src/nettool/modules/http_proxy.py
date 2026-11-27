"""HTTP proxy module skeleton for HTTP->HTTPS downgrade analysis."""

from nettool.modules.base import BaseModule


class HttpProxyModule(BaseModule):
    """Transparent HTTP proxy mediating client HTTP and upstream HTTPS sessions.

    Responsibilities to implement:
    - Accept redirected client HTTP connections on `config.proxy_port`.
    - Establish upstream TLS connections to the real server when needed.
    - Rewrite `https://` redirects/links/form actions to `http://` and strip
      `Strict-Transport-Security` and `Secure` cookie attributes, while tracking
      session state and avoiding self-loops when combined with DNS interception.
    """

    name = "http_proxy"

    def setup(self) -> None:
        """TODO: Bind local proxy socket and configure TCP/80 redirect rules."""
        raise NotImplementedError("HttpProxyModule.setup() is not implemented yet.")

    def start(self) -> None:
        """TODO: Start async/threaded proxy server loop."""
        raise NotImplementedError("HttpProxyModule.start() is not implemented yet.")

    def stop(self) -> None:
        """TODO: Shut down proxy listener and active connections."""
        raise NotImplementedError("HttpProxyModule.stop() is not implemented yet.")

    def cleanup(self) -> None:
        """TODO: Remove temporary TCP/80 PREROUTING redirect rules."""
        raise NotImplementedError("HttpProxyModule.cleanup() is not implemented yet.")
