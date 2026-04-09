"""bench-udp command — deep SOCKS5 UDP ASSOCIATE benchmarking."""

import json
import logging
import math
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from proxer.proxy.parser import ProxyConfig
from proxer.udp.socks5 import (
    UdpSession,
    udp_associate,
    dns_ping,
)

logger = logging.getLogger(__name__)


@dataclass
class BenchmarkResult:
    """Benchmark results for a single proxy."""

    proxy: ProxyConfig
    # Setup time test
    setup_times: list[float] = field(default_factory=list)
    setup_failures: int = 0
    # Concurrent sessions test
    max_concurrent: int = 0
    concurrent_alive: int = 0
    # Burst connect test
    burst_times: list[float] = field(default_factory=list)
    burst_failures: int = 0
    burst_total_ms: float = 0
    # Error during entire benchmark
    error: Optional[str] = None


def _bench_setup_time(
    proxy: ProxyConfig, count: int, timeout: float
) -> tuple[list[float], int]:
    """Test sequential connection setup times.

    Returns:
        Tuple of (list of setup times in ms, failure count).
    """
    times: list[float] = []
    failures = 0

    for i in range(count):
        try:
            session = udp_associate(proxy, timeout=timeout)
            times.append(session.setup_time_ms)
            session.close()
        except Exception as e:
            failures += 1
            logger.debug("  Setup %d failed: %s", i + 1, e)

    return times, failures


def _bench_concurrent(
    proxy: ProxyConfig, target: int, timeout: float
) -> tuple[int, int]:
    """Test max concurrent UDP sessions.

    Returns:
        Tuple of (sessions opened, sessions verified alive).
    """
    sessions: list[UdpSession] = []

    for i in range(target):
        try:
            session = udp_associate(proxy, timeout=timeout)
            sessions.append(session)
        except Exception as e:
            logger.debug(
                "  Concurrent %d failed: %s (max reached: %d)",
                i + 1, e, len(sessions),
            )
            break

    # Verify alive
    alive = 0
    for session in sessions:
        try:
            rtt_ms, resp_len = dns_ping(session)
            if resp_len > 10:
                alive += 1
        except Exception:
            pass

    # Cleanup
    for session in sessions:
        session.close()

    return len(sessions), alive


def _bench_burst(
    proxy: ProxyConfig, count: int, timeout: float
) -> tuple[list[float], int, float]:
    """Test parallel connection burst.

    Returns:
        Tuple of (list of setup times in ms, failure count, total wall-clock ms).
    """
    times: list[float] = []
    failures = 0
    sessions: list[UdpSession] = []
    lock = threading.Lock()

    def do_connect(_idx: int) -> Optional[float]:
        try:
            session = udp_associate(proxy, timeout=timeout)
            with lock:
                sessions.append(session)
            return session.setup_time_ms
        except Exception:
            return None

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(do_connect, i) for i in range(count)]
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                times.append(result)
            else:
                failures += 1

    total_ms = (time.perf_counter() - start) * 1000

    # Cleanup
    for session in sessions:
        session.close()

    return times, failures, total_ms


def bench_single(
    proxy: ProxyConfig, sessions: int = 20, timeout: float = 15
) -> BenchmarkResult:
    """Run the full benchmark suite on one proxy.

    Args:
        proxy: Proxy to benchmark.
        sessions: Number of sessions per test.
        timeout: Per-session timeout in seconds.

    Returns:
        BenchmarkResult with all test data.
    """
    result = BenchmarkResult(proxy=proxy)

    logger.info("  Benchmarking %s...", proxy.display())

    # Test 1: Setup time
    logger.info("    [1/3] Setup time (%d sequential connects)...", sessions)
    result.setup_times, result.setup_failures = _bench_setup_time(
        proxy, sessions, timeout
    )
    if result.setup_times:
        logger.info(
            "    → min=%.0fms max=%.0fms mean=%.0fms (%d failures)",
            min(result.setup_times),
            max(result.setup_times),
            statistics.mean(result.setup_times),
            result.setup_failures,
        )
    else:
        logger.warning("    → All %d connects failed", sessions)

    # Test 2: Concurrent sessions
    logger.info("    [2/3] Concurrent sessions (target: %d)...", sessions)
    result.max_concurrent, result.concurrent_alive = _bench_concurrent(
        proxy, sessions, timeout
    )
    logger.info(
        "    → Opened: %d | Alive: %d",
        result.max_concurrent, result.concurrent_alive,
    )

    # Test 3: Burst connect
    burst_count = min(sessions, 30)
    logger.info("    [3/3] Burst connect (%d parallel)...", burst_count)
    result.burst_times, result.burst_failures, result.burst_total_ms = (
        _bench_burst(proxy, burst_count, timeout)
    )
    if result.burst_times:
        logger.info(
            "    → Total: %.0fms | Mean: %.0fms | Max: %.0fms (%d failures)",
            result.burst_total_ms,
            statistics.mean(result.burst_times),
            max(result.burst_times),
            result.burst_failures,
        )
    else:
        logger.warning("    → All burst connects failed")

    return result


def bench_batch(
    proxies: list[ProxyConfig],
    batch_size: int = 5,
    sessions: int = 20,
    timeout: float = 15,
) -> list[BenchmarkResult]:
    """Benchmark all proxies in batches.

    Benchmarks run sequentially per proxy (each benchmark is already
    resource-intensive), but proxies are processed in batches for
    progress tracking.

    Args:
        proxies: List of proxies to benchmark.
        batch_size: Number of proxies per progress batch.
        sessions: Number of sessions per test.
        timeout: Per-session timeout in seconds.

    Returns:
        List of BenchmarkResult for all proxies.
    """
    total_batches = math.ceil(len(proxies) / batch_size)
    all_results: list[BenchmarkResult] = []

    logger.info(
        "Benchmarking %d proxies (%d sessions per test)",
        len(proxies), sessions,
    )

    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(start + batch_size, len(proxies))
        batch = proxies[start:end]

        logger.info(
            "=" * 60 + "\nBatch %d/%d: proxies %d-%d\n" + "=" * 60,
            batch_idx + 1, total_batches, start + 1, end,
        )

        for proxy in batch:
            result = bench_single(proxy, sessions, timeout)
            all_results.append(result)

    # Final summary
    logger.info("=" * 60)
    logger.info("✅ All benchmarks complete (%d proxies)", len(all_results))
    logger.info("=" * 60)

    return all_results


def write_results(results: list[BenchmarkResult], output_path: str) -> None:
    """Write benchmark results to a JSON file."""
    def _stats(times: list[float]) -> dict:
        if not times:
            return {}
        sorted_t = sorted(times)
        return {
            "min_ms": round(min(times), 1),
            "max_ms": round(max(times), 1),
            "mean_ms": round(statistics.mean(times), 1),
            "median_ms": round(statistics.median(times), 1),
            "p95_ms": round(sorted_t[int(len(sorted_t) * 0.95)], 1) if len(sorted_t) > 1 else round(sorted_t[0], 1),
        }

    report = {
        "command": "bench-udp",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "results": [
            {
                "proxy": f"{r.proxy.scheme}://{r.proxy.host}:{r.proxy.port}",
                "setup_time": {
                    **_stats(r.setup_times),
                    "failures": r.setup_failures,
                },
                "concurrent": {
                    "opened": r.max_concurrent,
                    "alive": r.concurrent_alive,
                },
                "burst": {
                    "total_ms": round(r.burst_total_ms, 1),
                    **_stats(r.burst_times),
                    "failures": r.burst_failures,
                },
            }
            for r in results
        ],
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Results written to %s", output_path)
