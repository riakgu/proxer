"""CLI entrypoint for proxer — subcommand dispatcher."""

import argparse
import logging
import sys

from proxer import config
from proxer.proxy.loader import load_proxies
from proxer.proxy.parser import parse_proxy, ProxyConfig


def _load_and_parse(args) -> list[ProxyConfig]:
    """Load and parse proxies from file, exiting on failure."""
    logger = logging.getLogger("proxer")

    try:
        raw_proxies = load_proxies(args.file)
    except FileNotFoundError as e:
        logger.error("❌ %s", e)
        sys.exit(1)

    if not raw_proxies:
        logger.error("❌ Proxy file is empty: %s", args.file)
        sys.exit(1)

    parsed: list[ProxyConfig] = []
    for raw in raw_proxies:
        try:
            parsed.append(parse_proxy(raw))
        except ValueError as e:
            logger.warning("Skipping invalid proxy: %s — %s", raw, e)

    if not parsed:
        logger.error("❌ No valid proxies found.")
        sys.exit(1)

    return parsed


# ─── Subcommand handlers ─────────────────────────────────────────


def cmd_check(args) -> None:
    """Browser-based proxy check (existing behavior)."""
    from proxer.browser.batch_runner import run_batches

    logger = logging.getLogger("proxer")
    logger.info("🚀 Proxer — Browser Proxy Checker")
    logger.info("File: %s | Batch size: %d", args.file, args.batch_size)

    try:
        raw_proxies = load_proxies(args.file)
    except FileNotFoundError as e:
        logger.error("❌ %s", e)
        sys.exit(1)

    if not raw_proxies:
        logger.error("❌ Proxy file is empty: %s", args.file)
        sys.exit(1)

    run_batches(raw_proxies, args.batch_size, args.url)


def cmd_check_udp(args) -> None:
    """Quick UDP ASSOCIATE pass/fail for each proxy."""
    from proxer.udp.checker import check_batch, write_results

    logger = logging.getLogger("proxer")
    logger.info("🚀 Proxer — UDP ASSOCIATE Checker")
    logger.info("File: %s | Batch size: %d | Timeout: %ds",
                args.file, args.batch_size, args.timeout)

    proxies = _load_and_parse(args)
    results = check_batch(proxies, args.batch_size, args.timeout)

    if args.output:
        write_results(results, args.output)


def cmd_bench_udp(args) -> None:
    """Deep UDP ASSOCIATE benchmarking."""
    from proxer.udp.benchmark import bench_batch, write_results

    logger = logging.getLogger("proxer")
    logger.info("🔥 Proxer — UDP ASSOCIATE Benchmark")
    logger.info("File: %s | Sessions: %d | Timeout: %ds",
                args.file, args.sessions, args.timeout)

    proxies = _load_and_parse(args)
    results = bench_batch(proxies, args.batch_size, args.sessions, args.timeout)

    if args.output:
        write_results(results, args.output)


def cmd_uptime_udp(args) -> None:
    """Long-running multi-proxy live monitor."""
    from proxer.udp.uptime import monitor_all, write_results

    logger = logging.getLogger("proxer")
    logger.info("🔌 Proxer — UDP Uptime Monitor")
    logger.info("File: %s | Interval: %.0fs | Duration: %s",
                args.file, args.interval,
                f"{args.duration}s" if args.duration > 0 else "indefinite")

    proxies = _load_and_parse(args)
    monitors = monitor_all(
        proxies,
        interval=args.interval,
        duration=args.duration,
        timeout=args.timeout,
    )

    if args.output:
        write_results(monitors, args.output)


# ─── CLI argument parser ─────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        prog="proxer",
        description="Batch proxy checker — TCP (browser) and UDP (SOCKS5) testing",
    )

    # Shared flags
    parser.add_argument(
        "--file", "-f",
        default=config.DEFAULT_PROXY_FILE,
        help=f"Path to proxy list file (default: {config.DEFAULT_PROXY_FILE})",
    )
    parser.add_argument(
        "--batch-size", "-b",
        type=int,
        default=config.DEFAULT_BATCH_SIZE,
        help=f"Number of proxies per batch (default: {config.DEFAULT_BATCH_SIZE})",
    )

    subparsers = parser.add_subparsers(dest="command")

    # ── check (browser) ──────────────────────────────
    sp_check = subparsers.add_parser(
        "check",
        help="Browser-based proxy check (default)",
    )
    sp_check.add_argument(
        "--url", "-u",
        default=config.DEFAULT_CHECK_URL,
        help=f"URL to open in each browser (default: {config.DEFAULT_CHECK_URL})",
    )
    sp_check.set_defaults(func=cmd_check)

    # ── check-udp ────────────────────────────────────
    sp_check_udp = subparsers.add_parser(
        "check-udp",
        help="Quick UDP ASSOCIATE pass/fail check",
    )
    sp_check_udp.add_argument(
        "--timeout", "-t",
        type=float,
        default=10,
        help="Per-proxy timeout in seconds (default: 10)",
    )
    sp_check_udp.add_argument(
        "--output", "-o",
        help="Path to write JSON results",
    )
    sp_check_udp.set_defaults(func=cmd_check_udp)

    # ── bench-udp ────────────────────────────────────
    sp_bench = subparsers.add_parser(
        "bench-udp",
        help="Deep UDP ASSOCIATE benchmarking",
    )
    sp_bench.add_argument(
        "--sessions", "-n",
        type=int,
        default=20,
        help="Sessions per test (default: 20)",
    )
    sp_bench.add_argument(
        "--timeout", "-t",
        type=float,
        default=15,
        help="Per-session timeout in seconds (default: 15)",
    )
    sp_bench.add_argument(
        "--output", "-o",
        help="Path to write JSON report",
    )
    sp_bench.set_defaults(func=cmd_bench_udp)

    # ── uptime-udp ───────────────────────────────────
    sp_uptime = subparsers.add_parser(
        "uptime-udp",
        help="Long-running multi-proxy live monitor",
    )
    sp_uptime.add_argument(
        "--interval", "-i",
        type=float,
        default=10,
        help="Seconds between pings (default: 10)",
    )
    sp_uptime.add_argument(
        "--duration", "-d",
        type=float,
        default=0,
        help="Total monitoring time in seconds; 0=indefinite (default: 0)",
    )
    sp_uptime.add_argument(
        "--timeout", "-t",
        type=float,
        default=10,
        help="Socket timeout in seconds (default: 10)",
    )
    sp_uptime.add_argument(
        "--output", "-o",
        help="Path to write JSON session log on exit",
    )
    sp_uptime.set_defaults(func=cmd_uptime_udp)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL, logging.INFO),
        format=config.LOG_FORMAT,
        force=True,
    )

    # Default to 'check' when no subcommand given
    if args.command is None:
        args.command = "check"
        args.url = config.DEFAULT_CHECK_URL
        args.func = cmd_check

    args.func(args)


if __name__ == "__main__":
    main()
