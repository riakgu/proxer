"""Run proxy checks in configurable batches using Playwright."""

import logging
import math

from playwright.sync_api import sync_playwright

from proxer.proxy.parser import ProxyConfig, parse_proxy
from proxer.browser.driver_factory import create_browser_context
from proxer import config

logger = logging.getLogger(__name__)


def run_batches(raw_proxies: list[str], batch_size: int, check_url: str) -> None:
    """Open browser tabs in batches, navigate to check URL, wait for user.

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

    with sync_playwright() as pw:
        for batch_idx in range(total_batches):
            start = batch_idx * batch_size
            end = min(start + batch_size, len(parsed))
            batch = parsed[start:end]

            logger.info("=" * 60)
            logger.info("Batch %d/%d: Opening proxies %d-%d...", batch_idx + 1, total_batches, start + 1, end)
            logger.info("=" * 60)

            # Each proxy gets its own browser instance (separate proxy per browser)
            browsers = []
            pages = []

            for i, (raw, proxy_config) in enumerate(batch, start=start + 1):
                try:
                    # Launch a separate browser per proxy for isolation
                    launch_opts = {"headless": False}

                    if proxy_config.has_auth:
                        launch_opts["proxy"] = {
                            "server": f"{proxy_config.scheme}://{proxy_config.host}:{proxy_config.port}",
                            "username": proxy_config.username,
                            "password": proxy_config.password,
                        }
                    else:
                        launch_opts["proxy"] = {
                            "server": f"{proxy_config.scheme}://{proxy_config.host}:{proxy_config.port}",
                        }

                    browser = pw.chromium.launch(**launch_opts)
                    browsers.append(browser)
                except Exception as e:
                    logger.error("  [%d] %s → Launch failed ✗ (%s)", i, proxy_config.display(), e)
                    continue

                try:
                    page = browser.new_page()
                    pages.append(page)
                    page.goto(check_url, timeout=config.PAGE_LOAD_TIMEOUT * 1000)

                    try:
                        body = page.locator("body").inner_text()[:200]
                        logger.info("  [%d] %s → Launched ✓ | %s", i, proxy_config.display(), body.replace('\n', ' '))
                    except Exception:
                        logger.info("  [%d] %s → Launched ✓", i, proxy_config.display())
                except Exception as e:
                    logger.warning("  [%d] %s → Browser open, page load failed ⚠ (%s)", i, proxy_config.display(), e)

            if browsers:
                try:
                    input(f"\n👉 Press ENTER to close batch {batch_idx + 1} and continue...")
                except (KeyboardInterrupt, EOFError):
                    logger.info("Interrupted. Closing all browsers...")
                    _close_all(browsers)
                    return
                _close_all(browsers)
            else:
                logger.warning("No browsers launched in batch %d, moving on.", batch_idx + 1)

        logger.info("✅ All batches complete.")


def _close_all(browsers: list) -> None:
    """Close all browsers, ignoring errors."""
    for browser in browsers:
        try:
            browser.close()
        except Exception:
            pass
