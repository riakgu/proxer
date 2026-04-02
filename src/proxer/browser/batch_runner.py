"""Run proxy checks in configurable batches."""

import logging
import math
from proxer.proxy.parser import ProxyConfig, parse_proxy
from proxer.browser.driver_factory import create_driver

logger = logging.getLogger(__name__)


def run_batches(raw_proxies: list[str], batch_size: int, check_url: str) -> None:
    """Open Chrome instances in batches, navigate to check URL, wait for user.

    Args:
        raw_proxies: List of raw proxy strings from the loader.
        batch_size: Number of browsers to open per batch.
        check_url: URL to open in each browser.
    """
    # Parse all proxies, collecting valid ones and logging invalid
    parsed: list[tuple[str, ProxyConfig]] = []
    for raw in raw_proxies:
        try:
            proxy_config = parse_proxy(raw)
            parsed.append((raw, proxy_config))
        except ValueError as e:
            logger.warning("Skipping invalid proxy: %s — %s", raw, e)

    if not parsed:
        logger.error("No valid proxies found. Nothing to do.")
        return

    total_batches = math.ceil(len(parsed) / batch_size)
    logger.info("Loaded %d valid proxies in %d batches of %d", len(parsed), total_batches, batch_size)

    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(start + batch_size, len(parsed))
        batch = parsed[start:end]

        logger.info("=" * 60)
        logger.info("Batch %d/%d: Opening proxies %d-%d...", batch_idx + 1, total_batches, start + 1, end)
        logger.info("=" * 60)

        drivers = []
        for i, (raw, proxy_config) in enumerate(batch, start=start + 1):
            try:
                driver = create_driver(proxy_config)
                drivers.append(driver)
            except Exception as e:
                logger.error("  [%d] %s → Launch failed ✗ (%s)", i, proxy_config.display(), e)
                continue

            try:
                driver.get(check_url)
                logger.info("  [%d] %s → Chrome launched ✓", i, proxy_config.display())
            except Exception as e:
                logger.warning("  [%d] %s → Chrome open, page load failed ⚠ (%s)", i, proxy_config.display(), e)

        if drivers:
            try:
                input(f"\n👉 Press ENTER to close batch {batch_idx + 1} and continue...")
            except (KeyboardInterrupt, EOFError):
                logger.info("Interrupted. Closing all browsers...")
                _quit_all(drivers)
                return
            _quit_all(drivers)
        else:
            logger.warning("No browsers launched in batch %d, moving on.", batch_idx + 1)

    logger.info("✅ All batches complete.")


def _quit_all(drivers: list) -> None:
    """Quit all drivers, ignoring errors."""
    for driver in drivers:
        try:
            driver.quit()
        except Exception:
            pass
