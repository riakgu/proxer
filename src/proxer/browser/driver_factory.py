"""Create Chrome driver instances with proxy binding.

Simple port-based proxy: uses --proxy-server Chrome flag.
Authenticated proxy: additionally loads a Chrome extension that
auto-fills proxy credentials.
"""

import logging
import os
import platform
import shutil
import tempfile
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

from proxer import config
from proxer.proxy.parser import ProxyConfig
from proxer.browser.auth_extension import create_auth_extension_zip

logger = logging.getLogger(__name__)


def _detect_chrome_binary() -> Optional[str]:
    """Auto-detect Chrome/Chromium binary path."""
    chrome_bin = (
        os.environ.get("CHROME_BIN")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
        or shutil.which("google-chrome")
        or shutil.which("chrome")
        or shutil.which("chrome.exe")
    )
    if chrome_bin:
        return chrome_bin

    if platform.system() == "Windows":
        candidates = [
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        for candidate in candidates:
            if candidate and os.path.exists(candidate):
                return candidate
    return None


def create_driver(proxy_config: ProxyConfig) -> webdriver.Chrome:
    """Create a Chrome instance bound to the given proxy.

    Args:
        proxy_config: Parsed proxy configuration.

    Returns:
        A Chrome WebDriver instance.
    """
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-infobars")
    options.add_argument("--disable-notifications")

    # Each instance gets its own user-data-dir to avoid profile lock conflicts
    user_data_dir = tempfile.mkdtemp(prefix="proxer_chrome_")
    options.add_argument(f"--user-data-dir={user_data_dir}")

    # Proxy binding
    if proxy_config.has_auth:
        # Extension configures proxy + auth in one context
        ext_zip = create_auth_extension_zip(
            proxy_config.host, proxy_config.port,
            proxy_config.username, proxy_config.password,
            scheme=proxy_config.scheme,
        )
        options.add_extension(ext_zip)
        logger.debug("Loaded auth extension from %s", ext_zip)
    else:
        # Simple port-based proxy via Chrome flag
        proxy_addr = f"{proxy_config.scheme}://{proxy_config.host}:{proxy_config.port}"
        options.add_argument(f"--proxy-server={proxy_addr}")

    chrome_bin = _detect_chrome_binary()
    if chrome_bin:
        options.binary_location = chrome_bin

    chromedriver_path = os.environ.get("CHROMEDRIVER_PATH") or shutil.which("chromedriver")

    if chromedriver_path:
        service = Service(chromedriver_path)
        driver = webdriver.Chrome(service=service, options=options)
    else:
        driver = webdriver.Chrome(options=options)

    driver.implicitly_wait(config.IMPLICIT_WAIT)
    driver.set_page_load_timeout(config.PAGE_LOAD_TIMEOUT)

    logger.info("Chrome launched with proxy: %s", proxy_config.display())
    return driver
