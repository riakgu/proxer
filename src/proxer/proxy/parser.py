"""Parse proxy strings into structured ProxyConfig objects."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProxyConfig:
    """Structured proxy configuration."""
    protocol: str
    host: str
    port: int
    username: str | None = None
    password: str | None = None

    def display(self) -> str:
        """Human-readable string with masked password."""
        proto_label = self.protocol.upper()
        if self.username:
            return f"{self.username}:***@{self.host}:{self.port} ({proto_label})"
        return f"{self.host}:{self.port} ({proto_label})"

    def as_selenium_wire_url(self) -> str:
        """Format as URL for selenium-wire proxy config."""
        scheme = "socks5" if self.protocol == "socks5" else "http"
        if self.username and self.password:
            return f"{scheme}://{self.username}:{self.password}@{self.host}:{self.port}"
        return f"{scheme}://{self.host}:{self.port}"


def parse_proxy(raw: str) -> ProxyConfig:
    """Parse a raw proxy string into a ProxyConfig.

    Supported formats:
        host:port                       → HTTP unauthenticated
        user:pass:host:port             → HTTP authenticated
        socks5://host:port              → SOCKS5 unauthenticated
        socks5://user:pass:host:port    → SOCKS5 authenticated

    Raises:
        ValueError: If the format is not recognized or port is invalid.
    """
    protocol = "http"
    remainder = raw.strip()

    if remainder.startswith("socks5://"):
        protocol = "socks5"
        remainder = remainder[len("socks5://"):]

    parts = remainder.split(":")

    if len(parts) == 2:
        host, port_str = parts
        return ProxyConfig(protocol=protocol, host=host, port=_parse_port(port_str))

    if len(parts) == 4:
        username, password, host, port_str = parts
        return ProxyConfig(
            protocol=protocol, host=host, port=_parse_port(port_str),
            username=username, password=password,
        )

    raise ValueError(f"Invalid proxy format: {raw!r}")


def _parse_port(port_str: str) -> int:
    """Parse and validate port number."""
    try:
        port = int(port_str)
    except ValueError:
        raise ValueError(f"Invalid port: {port_str!r}")
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid port: {port} (must be 1-65535)")
    return port
