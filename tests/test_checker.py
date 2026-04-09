"""Tests for proxer.udp.checker — check-udp command logic."""

from unittest.mock import patch, MagicMock
import json
import os

import pytest

from proxer.proxy.parser import ProxyConfig
from proxer.udp.checker import CheckResult, check_single, check_batch, write_results
from proxer.udp.socks5 import UdpSession


def _proxy(port=10001):
    return ProxyConfig(host="192.168.0.50", port=port, scheme="socks5")


# ─── check_single ────────────────────────────────────────────────


class TestCheckSingle:
    @patch("proxer.udp.checker.dns_ping")
    @patch("proxer.udp.checker.udp_associate")
    def test_success(self, mock_assoc, mock_ping):
        session = MagicMock(spec=UdpSession)
        session.setup_time_ms = 42.0
        mock_assoc.return_value = session
        mock_ping.return_value = (35.0, 64)

        result = check_single(_proxy())

        assert result.success is True
        assert result.setup_time_ms == 42.0
        assert result.rtt_ms == 35.0
        assert result.error is None
        session.close.assert_called_once()

    @patch("proxer.udp.checker.udp_associate")
    def test_connect_failure(self, mock_assoc):
        mock_assoc.side_effect = ConnectionError("refused")

        result = check_single(_proxy())

        assert result.success is False
        assert "refused" in result.error

    @patch("proxer.udp.checker.dns_ping")
    @patch("proxer.udp.checker.udp_associate")
    def test_dns_ping_failure(self, mock_assoc, mock_ping):
        session = MagicMock(spec=UdpSession)
        session.setup_time_ms = 40.0
        mock_assoc.return_value = session
        mock_ping.side_effect = TimeoutError("timed out")

        result = check_single(_proxy())

        assert result.success is False
        assert result.setup_time_ms == 40.0
        assert "timed out" in result.error
        session.close.assert_called_once()

    @patch("proxer.udp.checker.dns_ping")
    @patch("proxer.udp.checker.udp_associate")
    def test_short_response(self, mock_assoc, mock_ping):
        session = MagicMock(spec=UdpSession)
        session.setup_time_ms = 40.0
        mock_assoc.return_value = session
        mock_ping.return_value = (30.0, 5)  # Too short

        result = check_single(_proxy())

        assert result.success is False
        assert "too short" in result.error


# ─── check_batch ─────────────────────────────────────────────────


class TestCheckBatch:
    @patch("proxer.udp.checker.check_single")
    def test_batch_collects_results(self, mock_check):
        proxies = [_proxy(p) for p in range(10001, 10005)]
        mock_check.side_effect = [
            CheckResult(proxy=p, success=True, setup_time_ms=40, rtt_ms=30)
            for p in proxies
        ]

        results = check_batch(proxies, batch_size=2, timeout=5)

        assert len(results) == 4
        assert all(r.success for r in results)
        assert mock_check.call_count == 4

    @patch("proxer.udp.checker.check_single")
    def test_batch_handles_mixed_results(self, mock_check):
        proxies = [_proxy(10001), _proxy(10002)]
        mock_check.side_effect = [
            CheckResult(proxy=proxies[0], success=True, setup_time_ms=40, rtt_ms=30),
            CheckResult(proxy=proxies[1], success=False, error="timeout"),
        ]

        results = check_batch(proxies, batch_size=5, timeout=5)

        assert results[0].success is True
        assert results[1].success is False


# ─── write_results ───────────────────────────────────────────────


class TestWriteResults:
    def test_writes_valid_json(self, tmp_path):
        results = [
            CheckResult(proxy=_proxy(10001), success=True, setup_time_ms=42, rtt_ms=35),
            CheckResult(proxy=_proxy(10002), success=False, error="refused"),
        ]
        path = str(tmp_path / "results.json")

        write_results(results, path)

        with open(path) as f:
            data = json.load(f)

        assert data["command"] == "check-udp"
        assert data["proxies_tested"] == 2
        assert data["summary"]["passed"] == 1
        assert data["summary"]["failed"] == 1
        assert len(data["results"]) == 2
