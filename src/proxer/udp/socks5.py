"""Shared SOCKS5 UDP ASSOCIATE engine.

Provides the low-level handshake, packet building, and DNS ping
utilities used by check-udp, bench-udp, and uptime-udp commands.
"""

import logging
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Optional

from proxer.proxy.parser import ProxyConfig

logger = logging.getLogger(__name__)


@dataclass
class UdpSession:
    """An open SOCKS5 UDP ASSOCIATE session."""

    tcp: socket.socket
    udp: socket.socket
    relay_host: str
    relay_port: int
    setup_time_ms: float
    proxy: ProxyConfig

    def close(self) -> None:
        """Close both sockets, ignoring errors."""
        for sock in (self.udp, self.tcp):
            try:
                sock.close()
            except Exception:
                pass


def udp_associate(proxy: ProxyConfig, timeout: float = 10) -> UdpSession:
    """Perform SOCKS5 UDP ASSOCIATE handshake.

    Args:
        proxy: Proxy to connect through.
        timeout: Socket timeout in seconds.

    Returns:
        An open UdpSession ready for UDP traffic.

    Raises:
        ConnectionError: If the handshake fails at any stage.
        socket.timeout: If the connection times out.
    """
    start = time.perf_counter()

    # TCP control channel
    tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tcp.settimeout(timeout)

    try:
        tcp.connect((proxy.host, proxy.port))
    except Exception as e:
        tcp.close()
        raise ConnectionError(f"TCP connect failed: {e}") from e

    try:
        # SOCKS5 greeting: VER=5, NMETHODS=1, NO_AUTH=0
        tcp.sendall(b"\x05\x01\x00")
        resp = tcp.recv(2)
        if resp != b"\x05\x00":
            raise ConnectionError(f"SOCKS5 auth failed: {resp.hex()}")

        # UDP ASSOCIATE: VER=5, CMD=3, RSV=0, ATYP=1(IPv4), ADDR=0.0.0.0, PORT=0
        tcp.sendall(b"\x05\x03\x00\x01\x00\x00\x00\x00\x00\x00")
        resp = tcp.recv(10)

        if len(resp) < 10:
            raise ConnectionError(f"Short UDP ASSOCIATE reply: {resp.hex()}")
        if resp[1] != 0x00:
            raise ConnectionError(
                f"UDP ASSOCIATE rejected: reply code {resp[1]:#04x}"
            )

        # Parse relay address
        atyp = resp[3]
        if atyp == 0x01:  # IPv4
            relay_ip = socket.inet_ntoa(resp[4:8])
            relay_port = struct.unpack("!H", resp[8:10])[0]
        else:
            raise ConnectionError(f"Unexpected ATYP in reply: {atyp}")

        # 0.0.0.0 means "use the proxy host"
        if relay_ip == "0.0.0.0":
            relay_ip = proxy.host

    except Exception:
        tcp.close()
        raise

    # UDP data channel
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.settimeout(timeout)

    setup_ms = (time.perf_counter() - start) * 1000

    return UdpSession(
        tcp=tcp,
        udp=udp,
        relay_host=relay_ip,
        relay_port=relay_port,
        setup_time_ms=setup_ms,
        proxy=proxy,
    )


def build_socks5_udp_packet(
    dst_host: str, dst_port: int, payload: bytes
) -> bytes:
    """Wrap payload in a SOCKS5 UDP request header.

    Format: RSV(2) + FRAG(1) + ATYP(1) + DST.ADDR + DST.PORT(2) + DATA
    """
    buf = b"\x00\x00\x00"  # RSV + FRAG

    try:
        ip_bytes = socket.inet_aton(dst_host)
        buf += b"\x01" + ip_bytes  # ATYP=IPv4
    except OSError:
        # Domain name
        encoded = dst_host.encode()
        buf += b"\x03" + bytes([len(encoded)]) + encoded  # ATYP=Domain

    buf += struct.pack("!H", dst_port)
    buf += payload
    return buf


def build_dns_query(domain: str = "google.com", tx_id: int = 0xAABB) -> bytes:
    """Build a minimal DNS A query packet."""
    query = struct.pack("!H", tx_id)
    query += b"\x01\x00"  # Flags: standard query, recursion desired
    query += b"\x00\x01"  # Questions: 1
    query += b"\x00\x00"  # Answer RRs: 0
    query += b"\x00\x00"  # Authority RRs: 0
    query += b"\x00\x00"  # Additional RRs: 0

    for label in domain.split("."):
        query += bytes([len(label)]) + label.encode()
    query += b"\x00"      # Root label
    query += b"\x00\x01"  # Type: A
    query += b"\x00\x01"  # Class: IN

    return query


def dns_ping(
    session: UdpSession, domain: str = "google.com"
) -> tuple[float, int]:
    """Send a DNS A query through the session and measure RTT.

    Args:
        session: An open UdpSession.
        domain: Domain to query.

    Returns:
        Tuple of (round_trip_time_ms, response_bytes).

    Raises:
        socket.timeout: If no response within session timeout.
        Exception: On other socket errors.
    """
    query = build_dns_query(domain)
    packet = build_socks5_udp_packet("8.8.8.8", 53, query)

    t0 = time.perf_counter()
    session.udp.sendto(packet, (session.relay_host, session.relay_port))
    data, _ = session.udp.recvfrom(4096)
    rtt_ms = (time.perf_counter() - t0) * 1000

    return rtt_ms, len(data)
