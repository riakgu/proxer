"""Create Playwright browser contexts with proxy binding.

Uses Playwright's native proxy support, which handles
authentication transparently — no extensions or workarounds needed.
"""

import logging
from typing import Optional

from playwright.sync_api import Browser, BrowserContext, Playwright

from proxer.proxy.parser import ProxyConfig

logger = logging.getLogger(__name__)


def create_browser_context(
    browser: Browser,
    proxy_config: ProxyConfig,
) -> BrowserContext:
    """Create a browser context bound to the given proxy.

    Args:
        browser: Shared Playwright Browser instance.
        proxy_config: Parsed proxy configuration.

    Returns:
        A BrowserContext with proxy configured.
    """
    proxy_opts: Optional[dict] = None

    if proxy_config.has_auth:
        proxy_opts = {
            "server": f"{proxy_config.scheme}://{proxy_config.host}:{proxy_config.port}",
            "username": proxy_config.username,
            "password": proxy_config.password,
        }
    else:
        proxy_opts = {
            "server": f"{proxy_config.scheme}://{proxy_config.host}:{proxy_config.port}",
        }

    context = browser.new_context(proxy=proxy_opts)
    logger.info("Browser context created with proxy: %s", proxy_config.display())
    return context
