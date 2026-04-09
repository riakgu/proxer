"""Tests for CLI argument parsing and subcommand dispatch."""

import pytest

from proxer.cli import build_parser, cmd_check, cmd_check_udp, cmd_bench_udp, cmd_uptime_udp


class TestParser:
    def setup_method(self):
        self.parser = build_parser()

    # ── Default behavior ─────────────────────────────

    def test_no_args_defaults_to_no_command(self):
        args = self.parser.parse_args([])
        assert args.command is None

    def test_shared_flags_defaults(self):
        args = self.parser.parse_args([])
        assert args.file == "proxies.txt"
        assert args.batch_size == 5

    def test_shared_flags_override(self):
        args = self.parser.parse_args(["-f", "custom.txt", "-b", "10", "check"])
        assert args.file == "custom.txt"
        assert args.batch_size == 10

    # ── check ────────────────────────────────────────

    def test_check_subcommand(self):
        args = self.parser.parse_args(["check"])
        assert args.command == "check"
        assert args.func == cmd_check

    def test_check_url_default(self):
        args = self.parser.parse_args(["check"])
        assert "ip.moxy.my.id" in args.url

    def test_check_url_override(self):
        args = self.parser.parse_args(["check", "--url", "http://example.com"])
        assert args.url == "http://example.com"

    # ── check-udp ────────────────────────────────────

    def test_check_udp_subcommand(self):
        args = self.parser.parse_args(["check-udp"])
        assert args.command == "check-udp"
        assert args.func == cmd_check_udp

    def test_check_udp_defaults(self):
        args = self.parser.parse_args(["check-udp"])
        assert args.timeout == 10
        assert args.output is None

    def test_check_udp_flags(self):
        args = self.parser.parse_args(["check-udp", "-t", "5", "-o", "out.json"])
        assert args.timeout == 5
        assert args.output == "out.json"

    # ── bench-udp ────────────────────────────────────

    def test_bench_udp_subcommand(self):
        args = self.parser.parse_args(["bench-udp"])
        assert args.command == "bench-udp"
        assert args.func == cmd_bench_udp

    def test_bench_udp_defaults(self):
        args = self.parser.parse_args(["bench-udp"])
        assert args.sessions == 20
        assert args.timeout == 15
        assert args.output is None

    def test_bench_udp_flags(self):
        args = self.parser.parse_args(["bench-udp", "-n", "50", "-t", "20", "-o", "bench.json"])
        assert args.sessions == 50
        assert args.timeout == 20
        assert args.output == "bench.json"

    # ── uptime-udp ───────────────────────────────────

    def test_uptime_udp_subcommand(self):
        args = self.parser.parse_args(["uptime-udp"])
        assert args.command == "uptime-udp"
        assert args.func == cmd_uptime_udp

    def test_uptime_udp_defaults(self):
        args = self.parser.parse_args(["uptime-udp"])
        assert args.interval == 10
        assert args.duration == 0
        assert args.timeout == 10
        assert args.output is None

    def test_uptime_udp_flags(self):
        args = self.parser.parse_args([
            "uptime-udp", "-i", "5", "-d", "300", "-t", "15", "-o", "uptime.json"
        ])
        assert args.interval == 5
        assert args.duration == 300
        assert args.timeout == 15
        assert args.output == "uptime.json"
