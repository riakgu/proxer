"""Parse proxy strings into structured ProxyConfig objects."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProxyConfig:
    """Structured proxy configuration (port-based, no auth)."""
    host: str
    port: int

    def display(self) -> str:
        """Human-readable string."""
        return f"{self.host}:{self.port}"


def parse_proxy(raw: str) -> ProxyConfig:
    """Parse a raw proxy string into a ProxyConfig.

    Supported format:
        host:port  (e.g. 192.168.0.110:10001)

    Raises:
        ValueError: If the format is not recognized or port is invalid.
    """
    remainder = raw.strip()
    parts = remainder.split(":")

    if len(parts) != 2:
        raise ValueError(f"Invalid proxy format (expected host:port): {raw!r}")

    host, port_str = parts
    try:
        port = int(port_str)
    except ValueError:
        raise ValueError(f"Invalid port: {port_str!r}")
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid port: {port} (must be 1-65535)")

    return ProxyConfig(host=host, port=port)
