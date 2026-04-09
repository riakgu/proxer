"""uptime-udp command — long-running multi-proxy live monitoring."""

import json
import logging
import os
import sys
import time
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from proxer.proxy.parser import ProxyConfig
from proxer.udp.socks5 import UdpSession, udp_associate, dns_ping

logger = logging.getLogger(__name__)

# How many consecutive failures before marking DOWN
MAX_CONSECUTIVE_FAILURES = 3


@dataclass
class ProxyMonitor:
    """Live state for a single monitored proxy."""

    proxy: ProxyConfig
    session: Optional[UdpSession] = None
    status: str = "CONNECTING"  # UP, DOWN, CONNECTING
    total_pings: int = 0
    failures: int = 0
    consecutive_failures: int = 0
    rtts: list[float] = field(default_factory=list)
    start_time: float = 0
    last_rtt: Optional[float] = None
    error: Optional[str] = None


def _connect(monitor: ProxyMonitor, timeout: float) -> None:
    """Attempt to open a UDP session for the monitor."""
    try:
        monitor.session = udp_associate(monitor.proxy, timeout=timeout)
        monitor.status = "UP"
        monitor.start_time = time.time()
    except Exception as e:
        monitor.status = "DOWN"
        monitor.error = str(e)


def _ping(monitor: ProxyMonitor) -> None:
    """Send one DNS ping and update monitor state."""
    if monitor.session is None or monitor.status == "DOWN":
        return

    monitor.total_pings += 1
    try:
        rtt_ms, resp_len = dns_ping(monitor.session)
        if resp_len < 10:
            raise ValueError("DNS response too short")
        monitor.last_rtt = rtt_ms
        monitor.rtts.append(rtt_ms)
        monitor.consecutive_failures = 0
    except Exception as e:
        monitor.failures += 1
        monitor.consecutive_failures += 1
        monitor.last_rtt = None

        if monitor.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            monitor.status = "DOWN"
            monitor.error = str(e)


def _format_uptime(seconds: float) -> str:
    """Format seconds into a human-readable duration."""
    s = int(seconds)
    if s >= 3600:
        return f"{s // 3600}h{(s % 3600) // 60:02d}m"
    return f"{s // 60}m{s % 60:02d}s"


def _render_table(monitors: list[ProxyMonitor], clear: bool = True) -> str:
    """Render the live status table as a string."""
    lines = []

    header = f"{'PROXY':<25} {'STATUS':<8} {'UPTIME':<9} {'PINGS':>5} {'FAILS':>5} {'RTT(avg)':>8} {'LAST':>8}"
    lines.append(header)
    lines.append("─" * len(header))

    now = time.time()
    for m in monitors:
        proxy_label = f":{m.proxy.port} ({m.proxy.scheme.upper()})"
        if m.proxy.host != monitors[0].proxy.host:
            proxy_label = f"{m.proxy.host}:{m.proxy.port}"

        if m.status == "UP":
            status = "✓ UP"
        elif m.status == "DOWN":
            status = "✗ DOWN"
        else:
            status = "… WAIT"

        uptime = _format_uptime(now - m.start_time) if m.start_time else "—"
        avg_rtt = f"{sum(m.rtts) / len(m.rtts):.0f}ms" if m.rtts else "—"
        last = f"{m.last_rtt:.0f}ms" if m.last_rtt is not None else ("TIMEOUT" if m.total_pings > 0 else "—")

        lines.append(
            f"{proxy_label:<25} {status:<8} {uptime:<9} {m.total_pings:>5} {m.failures:>5} {avg_rtt:>8} {last:>8}"
        )

    return "\n".join(lines)


def _print_table(monitors: list[ProxyMonitor]) -> None:
    """Print the table, overwriting previous output."""
    table = _render_table(monitors)
    line_count = table.count("\n") + 1

    # Move cursor up and clear
    if hasattr(sys.stdout, "isatty") and sys.stdout.isatty():
        sys.stdout.write(f"\033[{line_count + 1}A")
        sys.stdout.write(f"\033[J")

    print(table)
    sys.stdout.flush()


def monitor_all(
    proxies: list[ProxyConfig],
    interval: float = 10,
    duration: float = 0,
    timeout: float = 10,
) -> list[ProxyMonitor]:
    """Open sessions for all proxies and monitor with periodic pings.

    Args:
        proxies: List of proxies to monitor.
        interval: Seconds between pings.
        duration: Total monitoring time (0 = indefinite, until Ctrl+C).
        timeout: Socket timeout for connections and pings.

    Returns:
        List of ProxyMonitor with final state.
    """
    monitors = [ProxyMonitor(proxy=p) for p in proxies]

    logger.info("Connecting to %d proxies...", len(proxies))

    # Connect all
    threads = []
    for m in monitors:
        t = threading.Thread(target=_connect, args=(m, timeout))
        t.start()
        threads.append(t)
    for t in threads:
        t.join()

    connected = sum(1 for m in monitors if m.status == "UP")
    down = len(monitors) - connected
    logger.info("Connected: %d | Failed: %d", connected, down)

    if connected == 0:
        logger.error("No proxies connected. Nothing to monitor.")
        return monitors

    logger.info(
        "Monitoring every %.0fs%s. Press Ctrl+C to stop.\n",
        interval,
        f" for {_format_uptime(duration)}" if duration > 0 else "",
    )

    # Print initial table + blank line to reserve space
    print(_render_table(monitors))

    start_time = time.time()
    try:
        while True:
            time.sleep(interval)

            # Check duration
            if duration > 0 and (time.time() - start_time) >= duration:
                break

            # Ping all active monitors concurrently
            threads = []
            for m in monitors:
                if m.status != "DOWN":
                    t = threading.Thread(target=_ping, args=(m,))
                    t.start()
                    threads.append(t)
            for t in threads:
                t.join()

            _print_table(monitors)

    except KeyboardInterrupt:
        logger.info("\nStopped by user.")

    # Close all sessions
    for m in monitors:
        if m.session:
            m.session.close()

    # Final report
    _print_final_report(monitors, time.time() - start_time)

    return monitors


def _print_final_report(monitors: list[ProxyMonitor], elapsed: float) -> None:
    """Print a summary report after monitoring ends."""
    print(f"\n{'=' * 60}")
    print(f"  MONITORING REPORT ({_format_uptime(elapsed)})")
    print(f"{'=' * 60}")

    up = sum(1 for m in monitors if m.status == "UP")
    down = sum(1 for m in monitors if m.status == "DOWN")
    print(f"  Proxies UP:   {up}/{len(monitors)}")
    print(f"  Proxies DOWN: {down}/{len(monitors)}")

    all_rtts = [rtt for m in monitors for rtt in m.rtts]
    if all_rtts:
        print(f"  RTT min:      {min(all_rtts):.0f}ms")
        print(f"  RTT max:      {max(all_rtts):.0f}ms")
        print(f"  RTT mean:     {sum(all_rtts) / len(all_rtts):.0f}ms")

    print(f"{'=' * 60}")


def write_results(monitors: list[ProxyMonitor], output_path: str) -> None:
    """Write monitoring results to a JSON file."""
    report = {
        "command": "uptime-udp",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "results": [
            {
                "proxy": f"{m.proxy.scheme}://{m.proxy.host}:{m.proxy.port}",
                "final_status": m.status,
                "uptime_s": round(time.time() - m.start_time, 1) if m.start_time else 0,
                "total_pings": m.total_pings,
                "failures": m.failures,
                "rtt_min_ms": round(min(m.rtts), 1) if m.rtts else None,
                "rtt_max_ms": round(max(m.rtts), 1) if m.rtts else None,
                "rtt_mean_ms": round(sum(m.rtts) / len(m.rtts), 1) if m.rtts else None,
                "error": m.error,
            }
            for m in monitors
        ],
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Results written to %s", output_path)
