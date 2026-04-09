"""Tests for proxer.udp.socks5 — packet building and handshake."""

import socket
import struct
from unittest.mock import MagicMock, patch, call

import pytest

from proxer.proxy.parser import ProxyConfig
from proxer.udp.socks5 import (
    build_dns_query,
    build_socks5_udp_packet,
    udp_associate,
    UdpSession,
)


# ─── build_socks5_udp_packet ─────────────────────────────────────


class TestBuildSocks5UdpPacket:
    def test_ipv4_destination(self):
        payload = b"\x01\x02\x03"
        result = build_socks5_udp_packet("8.8.8.8", 53, payload)

        # RSV(2) + FRAG(1) + ATYP=1(1) + IPv4(4) + PORT(2) + DATA
        assert result[:3] == b"\x00\x00\x00"  # RSV + FRAG
        assert result[3:4] == b"\x01"  # ATYP IPv4
        assert result[4:8] == socket.inet_aton("8.8.8.8")
        assert struct.unpack("!H", result[8:10])[0] == 53
        assert result[10:] == payload

    def test_domain_destination(self):
        payload = b"\xAA\xBB"
        result = build_socks5_udp_packet("google.com", 53, payload)

        assert result[:3] == b"\x00\x00\x00"  # RSV + FRAG
        assert result[3:4] == b"\x03"  # ATYP Domain
        assert result[4] == len("google.com")
        assert result[5 : 5 + len("google.com")] == b"google.com"
        port_offset = 5 + len("google.com")
        assert struct.unpack("!H", result[port_offset : port_offset + 2])[0] == 53
        assert result[port_offset + 2 :] == payload

    def test_empty_payload(self):
        result = build_socks5_udp_packet("1.2.3.4", 80, b"")
        # Should still have header, just no payload
        assert len(result) == 3 + 1 + 4 + 2  # RSV+FRAG + ATYP + IP + PORT


# ─── build_dns_query ─────────────────────────────────────────────


class TestBuildDnsQuery:
    def test_default_query(self):
        query = build_dns_query()
        # Transaction ID should be 0xAABB
        assert query[:2] == b"\xAA\xBB"
        # Should contain "google" and "com" labels
        assert b"\x06google\x03com\x00" in query
        # Type A (0x0001) and Class IN (0x0001) at the end
        assert query[-4:] == b"\x00\x01\x00\x01"

    def test_custom_domain(self):
        query = build_dns_query("example.org", tx_id=0x1234)
        assert query[:2] == struct.pack("!H", 0x1234)
        assert b"\x07example\x03org\x00" in query

    def test_custom_tx_id(self):
        query = build_dns_query(tx_id=0x0001)
        assert query[:2] == b"\x00\x01"


# ─── udp_associate (mocked) ──────────────────────────────────────


class TestUdpAssociate:
    def _make_proxy(self, host="192.168.0.50", port=10001):
        return ProxyConfig(host=host, port=port, scheme="socks5")

    @patch("proxer.udp.socks5.socket.socket")
    def test_successful_handshake(self, mock_socket_cls):
        """Simulate a successful SOCKS5 UDP ASSOCIATE."""
        mock_tcp = MagicMock()
        mock_udp = MagicMock()

        # First call creates TCP, second creates UDP
        mock_socket_cls.side_effect = [mock_tcp, mock_udp]

        # Auth response: VER=5, METHOD=0 (no auth)
        # UDP ASSOCIATE response: VER=5, REP=0, RSV=0, ATYP=1, IP=0.0.0.0, PORT=12345
        relay_port_bytes = struct.pack("!H", 12345)
        mock_tcp.recv.side_effect = [
            b"\x05\x00",
            b"\x05\x00\x00\x01\x00\x00\x00\x00" + relay_port_bytes,
        ]

        proxy = self._make_proxy()
        session = udp_associate(proxy, timeout=5)

        assert isinstance(session, UdpSession)
        assert session.relay_host == "192.168.0.50"  # 0.0.0.0 -> proxy host
        assert session.relay_port == 12345
        assert session.proxy == proxy
        assert session.setup_time_ms > 0

    @patch("proxer.udp.socks5.socket.socket")
    def test_auth_failure(self, mock_socket_cls):
        mock_tcp = MagicMock()
        mock_socket_cls.return_value = mock_tcp

        # Auth rejected
        mock_tcp.recv.return_value = b"\x05\xFF"

        proxy = self._make_proxy()
        with pytest.raises(ConnectionError, match="auth failed"):
            udp_associate(proxy)

    @patch("proxer.udp.socks5.socket.socket")
    def test_udp_associate_rejected(self, mock_socket_cls):
        mock_tcp = MagicMock()
        mock_socket_cls.return_value = mock_tcp

        # Auth OK, but UDP ASSOCIATE rejected (rep=0x07 = command not supported)
        mock_tcp.recv.side_effect = [
            b"\x05\x00",
            b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00",
        ]

        proxy = self._make_proxy()
        with pytest.raises(ConnectionError, match="rejected"):
            udp_associate(proxy)

    @patch("proxer.udp.socks5.socket.socket")
    def test_short_response(self, mock_socket_cls):
        mock_tcp = MagicMock()
        mock_socket_cls.return_value = mock_tcp

        mock_tcp.recv.side_effect = [
            b"\x05\x00",
            b"\x05\x00",  # Too short (< 10 bytes)
        ]

        proxy = self._make_proxy()
        with pytest.raises(ConnectionError, match="Short"):
            udp_associate(proxy)

    @patch("proxer.udp.socks5.socket.socket")
    def test_relay_with_real_ip(self, mock_socket_cls):
        """When relay returns a real IP (not 0.0.0.0), use that."""
        mock_tcp = MagicMock()
        mock_udp = MagicMock()
        mock_socket_cls.side_effect = [mock_tcp, mock_udp]

        relay_ip = socket.inet_aton("10.0.0.1")
        relay_port = struct.pack("!H", 9999)
        mock_tcp.recv.side_effect = [
            b"\x05\x00",
            b"\x05\x00\x00\x01" + relay_ip + relay_port,
        ]

        proxy = self._make_proxy()
        session = udp_associate(proxy)

        assert session.relay_host == "10.0.0.1"
        assert session.relay_port == 9999


# ─── UdpSession.close ────────────────────────────────────────────


class TestUdpSession:
    def test_close_ignores_errors(self):
        mock_tcp = MagicMock()
        mock_udp = MagicMock()
        mock_udp.close.side_effect = OSError("already closed")

        session = UdpSession(
            tcp=mock_tcp, udp=mock_udp,
            relay_host="x", relay_port=1,
            setup_time_ms=0, proxy=ProxyConfig(host="x", port=1),
        )
        # Should not raise
        session.close()
        mock_tcp.close.assert_called_once()
