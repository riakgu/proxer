"""check-udp command — quick UDP ASSOCIATE pass/fail per proxy."""

import json
import logging
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional

from proxer.proxy.parser import ProxyConfig
from proxer.udp.socks5 import udp_associate, dns_ping

logger = logging.getLogger(__name__)


@dataclass
class CheckResult:
    """Result of a single proxy UDP check."""

    proxy: ProxyConfig
    success: bool
    setup_time_ms: Optional[float] = None
    rtt_ms: Optional[float] = None
    error: Optional[str] = None


def check_single(proxy: ProxyConfig, timeout: float = 10) -> CheckResult:
    """Check one proxy: handshake → DNS ping → close.

    Args:
        proxy: Proxy to check.
        timeout: Per-operation timeout in seconds.

    Returns:
        CheckResult with pass/fail status.
    """
    try:
        session = udp_associate(proxy, timeout=timeout)
    except Exception as e:
        return CheckResult(proxy=proxy, success=False, error=str(e))

    try:
        rtt_ms, resp_len = dns_ping(session)
        if resp_len < 10:
            return CheckResult(
                proxy=proxy,
                success=False,
                setup_time_ms=session.setup_time_ms,
                error="DNS response too short",
            )
        return CheckResult(
            proxy=proxy,
            success=True,
            setup_time_ms=session.setup_time_ms,
            rtt_ms=rtt_ms,
        )
    except Exception as e:
        return CheckResult(
            proxy=proxy,
            success=False,
            setup_time_ms=session.setup_time_ms,
            error=str(e),
        )
    finally:
        session.close()


def check_batch(
    proxies: list[ProxyConfig],
    batch_size: int = 5,
    timeout: float = 10,
) -> list[CheckResult]:
    """Check all proxies in batches with concurrent execution.

    Args:
        proxies: List of proxies to check.
        batch_size: Number of concurrent checks per batch.
        timeout: Per-proxy timeout in seconds.

    Returns:
        List of CheckResult for all proxies.
    """
    total_batches = math.ceil(len(proxies) / batch_size)
    all_results: list[CheckResult] = []

    logger.info(
        "Checking %d proxies in %d batches of %d",
        len(proxies), total_batches, batch_size,
    )

    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(start + batch_size, len(proxies))
        batch = proxies[start:end]

        logger.info(
            "Batch %d/%d: checking proxies %d-%d...",
            batch_idx + 1, total_batches, start + 1, end,
        )

        # Concurrent execution within batch
        results: list[CheckResult] = [None] * len(batch)  # type: ignore
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            future_to_idx = {
                pool.submit(check_single, proxy, timeout): i
                for i, proxy in enumerate(batch)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                result = future.result()
                results[idx] = result

                # Print result immediately
                seq = start + idx + 1
                if result.success:
                    logger.info(
                        "  [%d/%d] %s → ✓ %.0fms setup, %.0fms RTT",
                        seq, len(proxies), result.proxy.display(),
                        result.setup_time_ms, result.rtt_ms,
                    )
                else:
                    logger.info(
                        "  [%d/%d] %s → ✗ %s",
                        seq, len(proxies), result.proxy.display(),
                        result.error,
                    )

        all_results.extend(results)

    # Summary
    passed = sum(1 for r in all_results if r.success)
    failed = len(all_results) - passed
    setup_times = [r.setup_time_ms for r in all_results if r.setup_time_ms is not None]
    rtts = [r.rtt_ms for r in all_results if r.rtt_ms is not None]

    logger.info("─" * 50)
    logger.info(
        "Passed: %d/%d (%.0f%%) | Avg setup: %.0fms | Avg RTT: %.0fms",
        passed, len(all_results),
        (passed / len(all_results) * 100) if all_results else 0,
        (sum(setup_times) / len(setup_times)) if setup_times else 0,
        (sum(rtts) / len(rtts)) if rtts else 0,
    )

    return all_results


def write_results(results: list[CheckResult], output_path: str) -> None:
    """Write check results to a JSON file.

    Args:
        results: List of check results.
        output_path: Path to write JSON to.
    """
    passed = sum(1 for r in results if r.success)
    setup_times = [r.setup_time_ms for r in results if r.setup_time_ms is not None]
    rtts = [r.rtt_ms for r in results if r.rtt_ms is not None]

    report = {
        "command": "check-udp",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "proxies_tested": len(results),
        "results": [
            {
                "proxy": f"{r.proxy.scheme}://{r.proxy.host}:{r.proxy.port}",
                "success": r.success,
                "setup_time_ms": r.setup_time_ms,
                "rtt_ms": r.rtt_ms,
                "error": r.error,
            }
            for r in results
        ],
        "summary": {
            "passed": passed,
            "failed": len(results) - passed,
            "avg_setup_ms": round(sum(setup_times) / len(setup_times), 1) if setup_times else None,
            "avg_rtt_ms": round(sum(rtts) / len(rtts), 1) if rtts else None,
        },
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Results written to %s", output_path)
