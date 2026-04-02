"""Parse proxy strings into structured ProxyConfig objects."""

from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse


@dataclass(frozen=True)
class ProxyConfig:
    """Structured proxy configuration."""
    host: str
    port: int
    username: Optional[str] = None
    password: Optional[str] = None

    @property
    def has_auth(self) -> bool:
        return self.username is not None and self.password is not None

    def display(self) -> str:
        """Human-readable string (password masked)."""
        base = f"{self.host}:{self.port}"
        if self.has_auth:
            return f"{self.username}:***@{base}"
        return base


def parse_proxy(raw: str) -> ProxyConfig:
    """Parse a raw proxy string into a ProxyConfig.

    Supported formats:
        host:port                          (e.g. 192.168.0.50:10000)
        http://user:pass@host:port         (e.g. http://user:pw@localhost:1080)

    Raises:
        ValueError: If the format is not recognized or port is invalid.
    """
    stripped = raw.strip()

    # URL-style with scheme (http://user:pass@host:port)
    if "://" in stripped:
        parsed = urlparse(stripped)
        if not parsed.hostname or not parsed.port:
            raise ValueError(f"Invalid proxy URL: {raw!r}")
        host = parsed.hostname
        port = parsed.port
        username = parsed.username or None
        password = parsed.password or None
        return ProxyConfig(host=host, port=port, username=username, password=password)

    # Simple host:port
    parts = stripped.split(":")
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
